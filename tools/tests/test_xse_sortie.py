"""Tests for tools/xse_sortie.py (FORMAT.md, 出击准备), using only the standard library.

Run with:
    uv run python -m unittest discover -s tools/tests -p "test_*.py"

Test logs are written to a temporary folder. Set XSE_SORTIE_LOGS to real log paths holding a
squad select export as the latest one (separated by os.pathsep) to also check the length cap on them.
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
import xse_sortie as xs  # noqa: E402

V = xq.load_spec()["version"]
CAP = 6000


def u(s):
    """Escape non-ASCII text the way the exporter does (\\uXXXX)."""
    return "".join(c if ord(c) < 128 else "\\u%04X" % ord(c) for c in s)


def soldier(sid, name, rank_n, cls, cls_t, in_squad=0, can_deploy="1", mental="准备", mental_t="eMentalState_Ready",
            hq="eStatus_Active", status="可供使用", n="", unit="", will="40/40", hp="5/5", aim=70, kills=0, extra=""):
    return u(f"SOLDIER|id={sid}|name={name}|nick='n{sid}'|rank=军衔{rank_n}|rank_n={rank_n}|class={cls}|class_t={cls_t}"
             f"|char_t=Soldier|status={status}|status_n={n}|status_unit={unit}|hq_status={hq}"
             f"|can_deploy={can_deploy}|mental={mental}|mental_t={mental_t}|will={will}|hp={hp}|aim={aim}|mob=12"
             f"|def=0|dodge=0|hack=0|psi=0|armor=0|in_squad={in_squad}|util_slots=2|util_used=1|pcs_slots=1"
             f"|comint=天才|comint_t=eComInt_Genius|kills={kills}{extra}")


def item(sid, slot, name, t, extra=""):
    return u(f"S_ITEM|id={sid}|slot=eInvSlot_{slot}|item={name}|item_t={t}{extra}")


def inv(name, t, qty, cat, tier, extra=""):
    return u(f"INV|item={name}|item_t={t}|qty={qty}|cat={cat}|tier={tier}{extra}")


SOLDIERS = [
    soldier(457, "Harald Larsen", 7, "游侠", "Ranger", in_squad=1, will="38/41", kills=30, extra="|ap=17|rank_kills=33"),
    u("S_ABIL|id=457|abil=斩杀|abil_t=SwordSlice"),
    u("S_ABIL|id=457|abil=Foo, Bar|abil_t=FooBar"),
    u("S_BOND|id=457|mate_id=475|mate=Xenia Gonzalez|level=2"),
    u("S_COHESION|id=457|mate_id=475|mate=Xenia Gonzalez|level=2|cohesion=50|threshold=50|compat=1.5|compat_label=高|ready=1"),
    u("S_TRAIT|id=457|trait=害怕灵能|trait_t=FearOfPsionics|desc=d"),
    u("S_TRAIT|id=457|trait=好特质|trait_t=Good|desc=d|positive=1"),
    u("S_PERK|id=457|rank_n=7|branch=2|abil=枪林弹雨|abil_t=HailOfBullets|ap_cost=14|can_buy=1"),
    u("S_PERK|id=457|rank_n=7|branch=3|abil=贵|abil_t=Dear|ap_cost=25|can_buy=1"),
    u("S_PERK|id=457|rank_n=7|branch=4|abil=不能|abil_t=No|ap_cost=10|can_buy=0"),
    u("S_PERK|id=457|rank_n=7|branch=5|abil=便宜|abil_t=Cheap|ap_cost=10|can_buy=1"),
    item(457, "PrimaryWeapon", "碎片枪", "Shotgun_MG", "|upg_slots=2|upg_used=0"),
    item(457, "SecondaryWeapon", "电弧剑", "Sword_MG"),
    item(457, "Armor", "守望护甲", "MediumPoweredArmor"),
    item(457, "Utility", "XPad", "XPad"),
    item(457, "Utility", "电浆榴弹", "AlienGrenade"),
    item(457, "CombatSim", "个人战斗芯片：终极速度 (+3 移动力)", "EpicPCSSpeed"),
    soldier(475, "Xenia Gonzalez", 7, "专家", "Specialist", in_squad=1, hp="6/10", aim=80,
            extra="|aim_abil=5|aim_gear=15|ap=5"),
    item(475, "PrimaryWeapon", "磁力步枪", "AssaultRifle_MG",
         "|upg_slots=2|upg_used=2|upgrades=终极微力扳机,高级自动装填器|upgrades_t=A,B"),
    u("S_BOND|id=475|mate_id=457|mate=Harald Larsen|level=2"),
    soldier(525, "Kenji Ogawa", 7, "灵能士兵", "PsiOperative", in_squad=1, will="56/67",
            extra="|psi=100|psi_gear=20|ap=0"),
    soldier(883, "Rosa Martinez", 4, "游侠", "Ranger", kills=5, extra="|rank_kills=7|rank_kills_next=10"),
    item(883, "PrimaryWeapon", "风暴枪", "Shotgun_BM", "|upg_slots=2|upg_used=1|upgrades=高级瞄准镜|upgrades_t=AimUpgrade_Adv"),
    u("S_COHESION|id=525|mate_id=883|mate=Rosa Martinez|level=0|cohesion=30|threshold=30|compat=1.5|compat_label=高|ready=1"),
    soldier(30912, "Fei Yuan", 3, "专家", "Specialist", mental="疲惫", mental_t="eMentalState_Tired"),
    item(30912, "PrimaryWeapon", "突击步枪", "AssaultRifle_CV", "|upg_slots=1|upg_used=0"),
    u("S_BOND|id=30912|mate_id=451|mate=Karin Karlsen|level=1"),
    soldier(451, "Karin Karlsen", 2, "灵能士兵", "PsiOperative", hq="eStatus_PsiTraining", status="错乱训练中",
            n="5", unit="天"),
    soldier(428, "Tracy Weaver", 6, "死神", "Reaper", can_deploy="0", mental="动摇", mental_t="eMentalState_Shaken"),
    item(428, "PrimaryWeapon", "岚", "ChosenShotgun_XCOM", "|upg_slots=4|upg_used=2|upgrades=终极枪托,终极扩展弹匣|upgrades_t=A,B"),
    item(428, "SecondaryWeapon", "太刀", "ChosenSword_XCOM"),
    soldier(53689, "Boris Gone", 5, "游侠", "Ranger", extra="|captured=1|captor=c|captor_t=Chosen_Warlock"),
    item(53689, "PrimaryWeapon", "黑矛", "ChosenSniperRifle_XCOM"),
]

# Primary and secondary weapons always carry classes / classes_t (FORMAT.md INV).
RIFLE = "|classes=专家,灵能士兵|classes_t=Specialist,PsiOperative"
INVENTORY = [
    inv("XPad", "XPad", "inf", "Tech", -1, "|weapon_cat=Utility|infinite=1"),
    inv("磁力步枪", "AssaultRifle_MG", "inf", "Weapon", 2,
        "|weapon_cat=rifle|infinite=1|upg_slots=2|upg_used=0" + RIFLE),
    inv("突击步枪", "AssaultRifle_CV", "inf", "Weapon", 0,
        "|weapon_cat=rifle|infinite=1|upg_slots=1|upg_used=0" + RIFLE),
    inv("碎片枪", "Shotgun_MG", "inf", "Weapon", 3,
        "|weapon_cat=shotgun|infinite=1|upg_slots=2|upg_used=0|classes=游侠|classes_t=Ranger"),
    inv("电弧剑", "Sword_MG", "inf", "Weapon", 2, "|weapon_cat=sword|infinite=1|classes=游侠|classes_t=Ranger"),
    inv("电浆榴弹", "AlienGrenade", "inf", "grenade", 2, "|weapon_cat=grenade|infinite=1"),
    inv("穿甲弹", "APRounds", 1, "Ammo", 1),
    inv("蓝屏子弹", "BluescreenRounds", 2, "Ammo", 1),
    inv("酸性炸弹", "AcidGrenadeMk2", 1, "grenade", 2, "|weapon_cat=grenade"),
    inv("心灵护盾", "MindShield", 1, "PsiDefense", 1),
    inv("战场扫描器", "BattleScanner", 1, "Tech", 1, "|weapon_cat=Utility"),
    inv("头颅接入器", "SKULLJACK", 2, "goldenpath", 1, "|weapon_cat=SKULLJACK"),
    inv("变种人数据存储装置", "AdventDatapad", 1, "Utility", 0),
    inv("灰人尸体", "CorpseSectoid", 15, "Resource", 0),
    inv("火焰喷射器", "Flamethrower", 1, "Weapon", 0, "|weapon_cat=heavy"),
    inv("微力扳机", "FreeFireUpgrade_Bsc", 2, "Upgrade", 0),
    inv("个人战斗芯片：高级适应 (+2 生命值)", "RarePCSConditioning", 1, "CombatSim", 1),
    inv("光束加农炮", "Cannon_BM", 1, "Weapon", 5,
        "|weapon_cat=cannon|modified=1|upg_slots=3|upg_used=2|upgrades=扩展弹匣,枪托|upgrades_t=A,B"
        "|classes=榴弹兵|classes_t=Grenadier"),
    inv("太刀", "ChosenSword_XCOM", 1, "Weapon", 6, "|weapon_cat=sword|classes=游侠|classes_t=Ranger"),
    inv("高斯步枪", "SniperRifle_MG", 1, "Weapon", 3, "|weapon_cat=sniper_rifle|classes=|classes_t="),
    inv("临时磁力步枪", "TLE_AssaultRifle_MG", 1, "Weapon", 2,
        "|weapon_cat=rifle|modified=1|tle_lock=1|upgrades=高级瞄准镜|upgrades_t=A" + RIFLE),
    inv("E.X.O.护甲", "HeavyPlatedArmor", 1, "Armor", 2),
    inv("临时游侠战地护甲", "RangerKevlarArmor", "inf", "Armor", 0, "|infinite=1|tle_lock=2"),
]

MISSIONS = [
    u("MISSION|id=86452|source=s|source_t=MissionSource_GuerillaOp|mission=消灭变种人载具中的目标"
      "|mission_t=NeutralizeTargetVehicle|op=op|region=西亚|region_t=R|difficulty=困难|reward=230 补给"
      "|expires_h=23|expiring=1|can_launch=1|squad_max=6"),
    u("M_REWARD|id=86452|reward=230 补给|reward_t=Reward_Supplies"),
    u("M_REWARD|id=86452|reward=79 情报|reward_t=Reward_Intel"),
    u("M_SITREP|id=86452|sitrep=自动防御设备|sitrep_t=AutomatedDefenses|negative=1|desc=d"),
    u("M_SITREP|id=86452|sitrep=好情境|sitrep_t=Good|negative=0|desc=d"),
    u("M_CHOSEN|id=86452|chosen=Kon-Rai|class=刺客|chosen_t=Chosen_Assassin"),
    u("M_ENEMIES|id=86452|status=ok|count=9|shadow_count=9|shadow_crew=原典, 未知|types=原典,重型MEC"
      "|types_t=Cyberus,AdvMEC_M2|unknown_types=0|cached_fl=12|cached_al=4|crew_t=Cyberus,Unknown"),
    u("MISSION|id=85564|source=s|source_t=MissionSource_AlienNetwork|mission=破坏外星人设施"
      "|mission_t=SabotageAlienFacility|op=op|region=东欧|region_t=R|difficulty=困难|reward=|can_launch=1|squad_max=6"),
    u("M_ENEMIES|id=85564|status=not_cached"),
    u("MISSION|id=856|source=s|source_t=MissionSource_Final|mission=突袭外星人要塞|mission_t=Fortress|op=op"
      "|region=|region_t=None|difficulty=极难|reward=|can_launch=0|locked=1|squad_max=6"),
]

THREATS = [
    u("CHOSEN|chosen_id=360|known=1|chosen=Kon-Rai|class=刺客|chosen_t=Chosen_Assassin|knowledge_pct=81"
      "|kn_level=2"),
    u("CHOSEN_TRAIT|chosen_id=360|kind=strength|slot=0|trait=暗影步|trait_t=A|desc=d"),
    u("CHOSEN_TRAIT|chosen_id=360|kind=strength|slot=1|hidden=1"),
    u("CHOSEN_TRAIT|chosen_id=360|kind=weakness|slot=0|trait=天敌：死神|trait_t=B|desc=d"),
    u("CHOSEN|chosen_id=361|known=0"),
]


def export(seq=1, screen="UISquadSelect", selected="86452", soldiers=None, inventory=None, missions=None,
           threats=None):
    begin = (f"BEGIN|v={V}|seq={seq}|trigger=squad_select_open|date=2035-09-10T09:06|history=1|realtime=1|load=1"
             f"|load_kind=save|rewind=0|campaign_changed=0|screen={screen}")
    if selected:
        begin += f"|selected_mission={selected}"
    body = [begin, "CAMPAIGN|campaign=c|difficulty=d"]
    for name, recs, main in (("inventory", INVENTORY if inventory is None else inventory, "INV|"),
                             ("soldiers", SOLDIERS if soldiers is None else soldiers, "SOLDIER|"),
                             ("missions", MISSIONS if missions is None else missions, "MISSION|"),
                             ("threats", THREATS if threats is None else threats, "CHOSEN|")):
        if recs is False:
            continue
        body += [f"SECTION|name={name}|count={sum(1 for r in recs if r.startswith(main))}"] + list(recs)
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


def log_text(bodies):
    lines = ["Log: Log file open, 12/17/26 11:00:00", "Init: synthetic"]
    lines += [f"[0006.{i:02d}] XSE: XSE|{b}" for i, b in enumerate(bodies)]
    return "\r\n".join(lines) + "\r\n"


def rec(text, rtype, **match):
    """Return the field dicts of rtype lines in text whose fields match."""
    out = []
    for line in text.splitlines():
        if not line.startswith(rtype + "|"):
            continue
        f = dict(p.split("=", 1) for p in line.split("|")[1:] if "=" in p)
        if all(f.get(k) == v for k, v in match.items()):
            out.append(f)
    return out


class SortieTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="xse_sortie_test_"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def run_tool(self, *exports, visibility="player", **kw):
        p = self.dir / "Launch.log"
        p.write_bytes(log_text([line for e in exports for line in e]).encode("utf-8"))
        return xs.sortie_text(str(p), visibility, **kw)

    # --- mission --------------------------------------------------------------------------------
    def test_mission_line(self):
        t = self.run_tool(export())
        self.assertIn("# sortie v=3 | export seq=1", t.splitlines()[0])
        m = rec(t, "SF_MIS")[0]
        self.assertEqual(m["id"], "86452")
        self.assertEqual(m["n"], "消灭变种人载具中的目标")
        self.assertEqual(m["t"], "NeutralizeTargetVehicle")
        self.assertEqual((m["reg"], m["diff"], m["max"], m["exp"]), ("西亚", "困难", "6", "1"))
        self.assertEqual(m["rw"], "230 补给,79 情报")
        self.assertEqual(m["sitrep"], "自动防御设备:d")   # negative sitreps only, name:effect
        self.assertNotIn("exp_h", m)
        self.assertNotIn("spoiler", m)

    def test_unit_reward_text_as_is(self):
        """A unit reward's text already holds rank and class; M_REWARD rank / class are not added again."""
        unit = u("M_REWARD|id=86452|reward=上校 Lok Xiao - 游侠|reward_t=Reward_Soldier|unit_id=7|rank=上校|class=游侠"
                 "|class_t=Ranger")
        missions = [unit if "Reward_Intel" in m else m for m in MISSIONS]
        self.assertEqual(rec(self.run_tool(export(missions=missions)), "SF_MIS")[0]["rw"], "230 补给,上校 Lok Xiao - 游侠")

    def test_enemy_player_uses_panel_text(self):
        e = rec(self.run_tool(export()), "SF_ENEMY")[0]
        self.assertEqual((e["cnt"], e["types"]), ("9", "原典/Cyberus,未知"))   # template from crew_t; Unknown dropped
        self.assertNotIn("spoiler", e)
        # Without crew_t (or with a list of another length) the panel names stay alone.
        missions = [m.replace("|crew_t=Cyberus,Unknown", "") for m in MISSIONS]
        self.assertEqual(rec(self.run_tool(export(missions=missions)), "SF_ENEMY")[0]["types"], "原典,未知")
        missions = [m.replace("|crew_t=Cyberus,Unknown", "|crew_t=Cyberus") for m in MISSIONS]
        self.assertEqual(rec(self.run_tool(export(missions=missions)), "SF_ENEMY")[0]["types"], "原典,未知")

    def test_enemy_and_expiry_spoilers_with_all(self):
        t = self.run_tool(export(), visibility="all")
        e = rec(t, "SF_ENEMY")[0]
        self.assertEqual((e["types"], e["spoiler"]), ("原典/Cyberus,重型MEC/AdvMEC_M2", "1"))
        m = rec(t, "SF_MIS")[0]
        self.assertEqual((m["exp_h"], m["spoiler"]), ("23", "1"))
        self.assertIn("# spoilers", t)

    def test_enemy_not_cached(self):
        t = self.run_tool(export(), mission="85564")
        self.assertEqual(rec(t, "SF_ENEMY")[0], {"id": "85564", "cache": "not_cached"})   # status= is the soldier's
        self.assertEqual(rec(t, "SF_CHOSEN"), [])

    def test_no_selected_mission(self):
        t = self.run_tool(export(selected=None, screen="UIFacilityGrid"))
        self.assertIn("# error: no mission selected in this export (screen=UIFacilityGrid); pass mission=<id>", t)
        self.assertIn("# missions that can launch: 86452 消灭变种人载具中的目标, 85564 破坏外星人设施", t)
        self.assertEqual(rec(t, "SF"), [])

    def test_unknown_mission(self):
        t = self.run_tool(export(), mission="1")
        self.assertIn("# error: mission 1 is not in this export", t)

    def test_locked_mission(self):
        m = rec(self.run_tool(export(), mission="856"), "SF_MIS")[0]
        self.assertEqual(m["can_launch"], "0")
        self.assertNotIn("rw", m)

    def test_chosen(self):
        c = rec(self.run_tool(export()), "SF_CHOSEN")[0]
        self.assertEqual((c["id"], c["n"], c["t"]), ("360", "刺客", "Chosen_Assassin"))
        # The level is the game's kn_level (set at month end), not the range knowledge_pct falls in.
        self.assertEqual(c["know"], "81(哨兵)")
        self.assertNotIn("lvl", c)
        # appear_pct missing = the Chosen may appear, so each trait comes with its effect.
        self.assertEqual((c["str"], c["weak"]), ("暗影步:d;未揭示", "天敌：死神:d"))

    def test_chosen_trait_effects_only_when_it_may_appear(self):
        def traits(pct):
            missions = [m + f"|appear_pct={pct}" if m.startswith("M_CHOSEN|") else m for m in MISSIONS]
            threats = [t.replace("trait_t=A|desc=d", "trait_t=A|" + u("desc=不会触发监视, 或反应射击。")) for t in THREATS]
            c = rec(self.run_tool(export(missions=missions, threats=threats)), "SF_CHOSEN")[0]
            return c["str"], c["weak"]
        self.assertEqual(traits(0), ("暗影步,未揭示", "天敌：死神"))
        self.assertEqual(traits(50), ("暗影步:不会触发监视, 或反应射击;未揭示", "天敌：死神:d"))

    def test_mission_source(self):
        self.assertEqual(rec(self.run_tool(export()), "SF_MIS")[0]["source_t"], "MissionSource_GuerillaOp")

    def test_chosen_without_kn_level(self):
        threats = [x.replace("|kn_level=2", "") for x in THREATS]
        c = rec(self.run_tool(export(threats=threats)), "SF_CHOSEN")[0]
        self.assertEqual(c["know"], "81")   # no level when the export has no kn_level

    def test_chosen_v13_appear_and_spawns(self):
        missions = [m.replace("chosen_t=Chosen_Assassin", "chosen_t=Chosen_Assassin|appear_pct=50|spawns=1")
                    for m in MISSIONS]
        c = rec(self.run_tool(export(missions=missions)), "SF_CHOSEN")[0]
        self.assertEqual(c["appear"], "50")
        self.assertNotIn("spawns", c)
        c = rec(self.run_tool(export(missions=missions), visibility="all"), "SF_CHOSEN")[0]
        self.assertEqual(c["spawns"], "1")

    def test_chosen_appear_held_by_the_gap(self):
        # The real retaliation export: appear_pct=0 because 1 mission passed since a Chosen appeared, gap 3.
        missions = [m.replace("chosen_t=Chosen_Assassin", "chosen_t=Chosen_Assassin|appear_pct=0|spawns=0")
                    for m in MISSIONS]
        threats = THREATS + ["AVATAR|doom=5/12|chosen_missions_since=1", "RULES|chosen_gap=3"]
        t = self.run_tool(export(missions=missions, threats=threats))
        self.assertEqual(rec(t, "SF_CHOSEN")[0]["appear"], "0(距上次天选者出场1个任务，满3个后才可能出场)")
        threats = THREATS + ["AVATAR|doom=5/12|chosen_missions_since=3", "RULES|chosen_gap=3"]
        self.assertEqual(rec(self.run_tool(export(missions=missions, threats=threats)), "SF_CHOSEN")[0]["appear"], "0")

    # --- soldiers -------------------------------------------------------------------------------
    def test_full_tier_is_the_squad(self):
        t = self.run_tool(export())
        self.assertEqual([f["id"] for f in rec(t, "SF")], ["457", "475", "525"])
        self.assertEqual([f["id"] for f in rec(t, "SF_GEAR")], ["457", "475", "525"])
        lines = [l.split("|")[0] + l.split("|")[1] for l in t.splitlines() if l.startswith(("SF|", "SF_GEAR|"))]
        self.assertEqual(lines[:2], ["SFid=457", "SF_GEARid=457"])   # two lines per soldier, joined by id

    def test_full_line(self):
        t = self.run_tool(export())
        h = rec(t, "SF", id="457")[0]
        self.assertEqual((h["n"], h["r"], h["c"], h["ci"]), ("Harald Larsen", "军衔7", "游侠", "天才"))
        self.assertEqual(h["will"], "38/41")
        self.assertNotIn("hp", h)   # full HP is left out
        self.assertEqual(h["ap"], "17(可买2,最低10)")   # can_buy perks costing <= personal AP
        self.assertEqual(h["est"], "1")
        self.assertTrue(t.splitlines()[[l.startswith("SF|id=457") for l in t.splitlines()].index(True)].endswith("|est=1"))
        self.assertEqual(h["bond"], "Xenia#475 L2(可升3)")   # first name#id; the full name only on its own line
        self.assertEqual(h["trait"], "害怕灵能")
        self.assertEqual(h["abil"], "斩杀,Foo， Bar")
        x = rec(t, "SF", id="475")[0]
        self.assertEqual((x["hp"], x["aim"], x["ap"]), ("6/10", "85+15", "5"))
        self.assertNotIn("est", x)
        self.assertEqual(x["will"], "40/40")   # will is always shown, full or not
        self.assertEqual(h["kills"], "30")   # highest rank: no rank_kills_next, no promotion progress
        self.assertEqual(x["bond"], "Harald#457 L2(可升3)")
        k = rec(t, "SF", id="525")[0]
        self.assertEqual(k["psi"], "100+20")
        self.assertNotIn("ap", k)
        self.assertEqual(k["bond_ready"], "Rosa#883")

    def test_gear_line(self):
        t = self.run_tool(export())
        g = rec(t, "SF_GEAR", id="457")[0]
        self.assertEqual(g["pri"], "碎片枪[0/2]")
        self.assertEqual((g["sec"], g["armor"]), ("电弧剑", "守望护甲"))
        self.assertEqual(g["util"], "电浆榴弹 1/2")   # XPad takes no slot
        self.assertEqual(g["pcs"], "终极速度 (+3 移动力) 1/1")
        g = rec(t, "SF_GEAR", id="475")[0]
        self.assertEqual(g["pri"], "磁力步枪[终极微力扳机、高级自动装填器 2/2]")
        self.assertEqual((g["util"], g["pcs"]), ("1/2", "0/1"))

    def test_summary_tier(self):
        t = self.run_tool(export())
        ids = [f["id"] for f in rec(t, "SF_SUM")]
        self.assertEqual(ids, ["883", "30912", "451"])   # roster order; can_deploy=0 and captured left out
        self.assertEqual(rec(t, "SF_SUM", id="883")[0]["bond_ready"], "Kenji#525")
        self.assertEqual(rec(t, "SF_SUM", id="30912")[0]["m"], "疲惫")
        self.assertEqual(rec(t, "SF_SUM", id="451")[0]["status"], "错乱训练中5d")
        self.assertEqual(set(rec(t, "SF_SUM", id="883")[0]), {"id", "n", "r", "c", "ci", "will", "kills", "bond_ready"})
        self.assertEqual(rec(t, "SF_SUM", id="883")[0]["kills"], "5(晋升7/10)")
        self.assertEqual(rec(t, "SF_SUM", id="30912")[0]["will"], "40/40")
        self.assertEqual(rec(t, "SF_SUM", id="30912")[0]["bond"], "Karin#451 L1")

    def test_weapon_holders(self):
        t = self.run_tool(export())
        # Outside the squad: Tracy cannot deploy but holds two Chosen weapons; Rosa's shotgun has an upgrade.
        # Fei's rifle has a slot but no upgrade; the captured Boris and the squad (SF_GEAR) are left out.
        self.assertEqual(rec(t, "SF_HOLD"), [
            {"kind": "chosen", "items": "岚(2配件):Tracy#428,太刀:Tracy#428"},
            {"kind": "upg", "items": "风暴枪(1配件):Rosa#883"}])
        # With who, the squad's Xenia is outside the full tier and listed; Rosa and Tracy are not.
        self.assertEqual(rec(self.run_tool(export(), who=["883", "428"]), "SF_HOLD"),
                         [{"kind": "upg", "items": "磁力步枪(2配件):Xenia#475"}])

    def test_unbonded_full_soldier_lists_ready_mates(self):
        t = self.run_tool(export(), who=["883"])
        r = rec(t, "SF", id="883")[0]
        self.assertEqual(r["bond_ready"], "Kenji#525")
        self.assertEqual(rec(t, "SF_SUM", id="525")[0]["bond_ready"], "Rosa#883")
        self.assertNotIn("bond_ready", rec(t, "SF_SUM", id="475")[0])

    def test_who_overrides_squad(self):
        t = self.run_tool(export(), who=["Rosa,tracy", "30912", "nobody"])   # CLI: repeated --who, comma lists
        self.assertEqual([f["id"] for f in rec(t, "SF")], ["428", "883", "30912"])
        self.assertEqual(rec(t, "SF", id="428")[0]["can_deploy"], "0")
        self.assertIn("# who: no soldier with id or name 'nobody'", t)
        self.assertIn("457", [f["id"] for f in rec(t, "SF_SUM")])

    def test_nobody_in_squad(self):
        soldiers = [s.replace("in_squad=1", "in_squad=0") for s in SOLDIERS]
        t = self.run_tool(export(soldiers=soldiers))
        self.assertEqual(rec(t, "SF"), [])
        self.assertIn("# nobody is in the squad", t)
        self.assertEqual(len(rec(t, "SF_SUM")), 6)

    def test_outside_squad_screen_note(self):
        t = self.run_tool(export(screen="UIMission_GOps"))
        self.assertIn("# not on the squad screen", t)

    # --- storage --------------------------------------------------------------------------------
    def test_inventory(self):
        t = self.run_tool(export())
        inv_ = {f["kind"]: f["items"] for f in rec(t, "SF_INV")}
        self.assertEqual(list(inv_), ["ammo", "grenade", "util", "heavy", "upg", "pcs", "weapon", "armor"])
        self.assertEqual(inv_["ammo"], "穿甲弹x1,蓝屏子弹x2")
        self.assertEqual(inv_["grenade"], "酸性炸弹x1")   # infinite plasma grenades are not listed
        self.assertEqual(inv_["util"], "心灵护盾x1,战场扫描器x1,头颅接入器x2")   # no datapad, no XPad
        self.assertEqual(inv_["heavy"], "火焰喷射器x1")
        self.assertEqual(inv_["upg"], "微力扳机x2")
        self.assertEqual(inv_["pcs"], "高级适应 (+2 生命值)x1")
        # Infinite magnetic rifle above Fei Yuan's tier-0 rifle (no count); modified cannon; Chosen sword above
        # the tier-2 sword in use; no class may use the sniper rifle; TLE locked.
        self.assertEqual(inv_["weapon"], "磁力步枪[0/2](c=专家、灵能士兵),光束加农炮[扩展弹匣、枪托 2/3](c=榴弹兵),"
                                         "太刀(c=游侠)")
        self.assertEqual(inv_["armor"], "E.X.O.护甲x1")

    def test_weapon_better_than_in_use(self):
        inventory = [i for i in INVENTORY if "AssaultRifle_MG" not in i]
        inventory.append(inv("线圈步枪", "AssaultRifle_Coil", 2, "Weapon", 3, "|weapon_cat=rifle" + RIFLE))
        t = self.run_tool(export(inventory=inventory))
        # Fei Yuan (Specialist, can deploy) uses the tier-0 rifle, so two spare tier-3 rifles are listed.
        self.assertIn("线圈步枪x2(c=专家、灵能士兵)", rec(t, "SF_INV", kind="weapon")[0]["items"])

    def test_weapon_classes(self):
        """Only classes that may equip a weapon are compared; nobody or not applicable (no classes_t): left out."""
        inventory = INVENTORY + [
            inv("Lonely", "Lonely_X", 1, "Weapon", 9, "|weapon_cat=sword|modified=1|classes=|classes_t="),
            inv("Odd", "Odd_X", 1, "Weapon", 9, "|weapon_cat=sword|modified=1"),
            # Rangers use tier-2 swords; a better sword only Templars may use is not compared with them.
            inv("Gauntlet", "Gauntlet_X", 1, "Weapon", 9, "|weapon_cat=sword|classes=圣殿骑士|classes_t=Templar")]
        items = rec(self.run_tool(export(inventory=inventory)), "SF_INV", kind="weapon")[0]["items"]
        self.assertIn("太刀(c=游侠)", items)
        for name in ("Lonely", "Odd", "Gauntlet"):
            self.assertNotIn(name, items)

    def test_empty_kinds_left_out(self):
        t = self.run_tool(export(inventory=[INVENTORY[0]]))
        self.assertEqual(rec(t, "SF_INV"), [])

    def test_missing_sections_do_not_crash(self):
        t = self.run_tool(export(inventory=False, threats=False))
        self.assertEqual(rec(t, "SF_INV"), [])
        self.assertEqual(rec(t, "SF_CHOSEN")[0]["n"], "刺客")
        t = self.run_tool(export(soldiers=False))
        self.assertEqual(rec(t, "SF"), [])

    def test_no_ui_hidden_footer(self):
        t = self.run_tool(export())
        self.assertIn("|max=6|", t)   # MISSION.squad_max is uiHidden but reports do not list such fields
        self.assertNotIn("# not shown in the game UI", t)

    def test_length_cap_on_a_full_scene(self):
        """Six full soldiers with long ability lists, 17 summary soldiers and a full storage stay under the cap."""
        soldiers = []
        for k in range(23):
            sid = 1000 + k
            soldiers.append(soldier(sid, f"Soldier Name{k:02d}", 7 - k // 4, "游侠", "Ranger", in_squad=int(k < 6),
                                    will="38/41", hp="6/10", extra="|ap=20"))
            if k < 6:
                soldiers += [u(f"S_ABIL|id={sid}|abil=技能名字{a}|abil_t=A{a}") for a in range(12)]
                soldiers += [u(f"S_PERK|id={sid}|rank_n=7|branch={a}|abil=x|abil_t=P{a}|ap_cost=10|can_buy=1")
                             for a in range(3)]
                soldiers += [item(sid, "PrimaryWeapon", "超铀相位加农炮", "SparkRifle_BM",
                                  "|upg_slots=3|upg_used=3|upgrades=高级扩展弹匣,高级枪托,终极瞄准镜|upgrades_t=A,B,C"),
                             item(sid, "SecondaryWeapon", "动力型BIT", "SparkBit_BM"),
                             item(sid, "Armor", "阳极氧化机身", "PoweredSparkArmor"),
                             item(sid, "Utility", "闪光榴弹", "FlashbangGrenade"),
                             item(sid, "Utility", "心灵护盾", "MindShield"),
                             item(sid, "CombatSim", "个人战斗芯片：终极集中 (+12 意志力)", "EpicPCSFocus")]
        inventory = INVENTORY + [inv(f"配件{k}", f"Upg{k}", 1, "Upgrade", 1) for k in range(10)]
        t = self.run_tool(export(soldiers=soldiers, inventory=inventory))
        self.assertEqual(len(rec(t, "SF")), 6)
        self.assertEqual(len(rec(t, "SF_SUM")), 17)
        self.assertLess(len(t), CAP)

    def test_length_cap_on_real_logs(self):
        paths = [p for p in os.environ.get("XSE_SORTIE_LOGS", "").split(os.pathsep) if p]
        if not paths:
            self.skipTest("set XSE_SORTIE_LOGS to check real squad select exports")
        for p in paths:
            for vis in ("player", "all"):
                with self.subTest(log=p, visibility=vis):
                    self.assertLess(len(xs.sortie_text(p, vis)), CAP)

    def test_short_keys(self):
        """Every key the report writes is a shared short key (xse_report.SHORT_KEYS)."""
        for vis in ("player", "all"):
            for kw in ({}, {"mission": "85564"}, {"who": ["428"]}):
                t = self.run_tool(export(), visibility=vis, **kw)
                keys = {p.split("=", 1)[0] for line in t.splitlines() if not line.startswith("#")
                        for p in line.split("|")[1:]}
                self.assertLessEqual(keys, set(xr.SHORT_KEYS))

    def test_bad_visibility(self):
        with self.assertRaises(xq.XseError):
            self.run_tool(export(), visibility="spoiler")


if __name__ == "__main__":
    unittest.main()
