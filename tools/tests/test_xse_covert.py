"""Tests for tools/xse_covert.py (FORMAT.md, 隐秘行动), using only the standard library.

Run with:
    uv run python -m unittest discover -s tools/tests -p "test_*.py"

Test logs are written to a temporary folder. Set XSE_COVERT_LOGS to real Launch.log paths
(separated by os.pathsep) to also check the length cap on real exports with covert actions.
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
import xse_covert as xc  # noqa: E402

V = xq.load_spec()["version"]


def u(s):
    """Escape non-ASCII text the way the exporter does (\\uXXXX)."""
    return "".join(c if ord(c) < 128 else "\\u%04X" % ord(c) for c in s)


def soldier(sid, name, rank_n, cls_t="Ranger", hq="eStatus_Active", mental_t="eMentalState_Ready",
            can_deploy="1", char_t="Soldier", extra=""):
    return u(f"SOLDIER|id={sid}|name={name}|nick=|rank=r|rank_n={rank_n}|class=c|class_t={cls_t}"
             f"|char_t={char_t}|status=s|status_n=|status_unit=|hq_status={hq}|can_deploy={can_deploy}"
             f"|mental=m|mental_t={mental_t}|will=40/40|hp=5/5|aim=70|mob=12|def=0|dodge=0|hack=0|psi=0"
             f"|in_squad=0|util_slots=1|util_used=0|pcs_slots=1|armor=0{extra}")


def staff(sid, name, kind="scientist", assignable="1", extra=""):
    return u(f"STAFF|id={sid}|name={name}|type={kind}|char_t=Scientist|skill=5|status=available|status_text=x"
             f"|assignable={assignable}{extra}")


def covert(aid, name, t, status="available", fac="死神", fac_t="Faction_Reapers", hours=96, days=4,
           reward="34 情报", risks="士兵受伤: 中等", risks_t="CovertActionRisk_SoldierWounded:1", extra=""):
    return u(f"COVERT|action_id={aid}|status={status}|faction={fac}|faction_t={fac_t}|objective=o|action={name}"
             f"|action_t={t}|hours={hours}|days={days}|location=l|reward={reward}|reward_details="
             f"|cost=|cost_t=|afford=1|risks={risks}|risks_t={risks_t}{extra}")


# Who the game lists for a plain soldier slot in the C-a scene (CA_STAFF.candidates, GetValidUnitsForSlot):
# not the tired, injured or robotic soldiers; the psi trainee is in.
FIT = "433,543,451,445"


def slot(aid, i, label="士兵", req=True, kind="soldier", slot_t="CovertActionSoldierStaffSlot", reward=None,
         reward_t=None, cands=FIT, extra=""):
    s = (f"CA_STAFF|action_id={aid}|slot={i}|{'required' if req else 'optional'}=1|type={kind}|slot_t={slot_t}"
         f"|empty=1|label={label}{extra}")
    if cands is not None and "|candidates=" not in extra:
        s += f"|candidates={cands}"
    if reward:
        s += f"|reward={reward}|reward_t={reward_t}"
    return u(s)


def cost(aid, pay, pay_t, removes="士兵受伤", afford="1"):
    return u(f"CA_COST|action_id={aid}|slot=0|cost={pay}|cost_t={pay_t}|afford={afford}"
             f"|reward=规避风险： {removes}|reward_t=Reward_DecreaseRisk")


def export(covert_lines, soldiers=(), staff_lines=(), rooms=(), resistance=(), events=(), threats=(),
           supplies=30, intel=50, elerium=93, seq=1):
    body = [f"BEGIN|v={V}|seq={seq}|trigger=avenger_open|date=2035-09-08T10:00|history=1|realtime=1|load=1"
            "|load_kind=save|rewind=0|campaign_changed=0|screen=UICovertActions",
            "CAMPAIGN|campaign=c|difficulty=d",
            "SECTION|name=resources|count=1",
            f"RESOURCES|supplies={supplies}|intel={intel}|alloys=1|elerium={elerium}|elerium_cores=0"]
    sections = [("soldiers", list(soldiers), "SOLDIER|"), ("staff", list(staff_lines), "STAFF|"),
                ("facilities", list(rooms), "ROOM|"), ("resistance", list(resistance), "FACTION|"),
                ("covert_actions", list(covert_lines), "COVERT|"), ("threats", list(threats), "CHOSEN|"),
                ("events", list(events), "EVENT|")]
    for name, lines, main in sections:
        if lines:
            body += [f"SECTION|name={name}|count={sum(1 for x in lines if x.startswith(main))}"] + lines
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


def log_text(bodies):
    lines = ["Log: Log file open, 12/17/26 11:00:00", "Init: synthetic"]
    lines += [f"[0006.{i:02d}] XSE: XSE|{b}" for i, b in enumerate(bodies)]
    return "\r\n".join(lines) + "\r\n"


def body(text):
    return [line for line in text.splitlines() if not line.startswith("#")]


def rec(lines, prefix):
    return [line for line in lines if line.startswith(prefix + "|")]


def fields(line):
    return dict(p.split("=", 1) for p in line.split("|")[1:])


# The C-a scene (09-08): no Ring, nothing running, nothing started this month.
SOLDIERS = [
    soldier(433, "Tom Ferguson", 4),
    soldier(543, "Valentina Fournier", 3, "Sharpshooter"),
    soldier(445, "Jamie Mitchell", 0, "Rookie"),
    soldier(469, "Adam Taylor", 7, "Sharpshooter", mental_t="eMentalState_Tired"),   # Tired: not for covert slots
    soldier(457, "Harald Larsen", 7, hq="eStatus_Healing", can_deploy="0"),            # Injured
    soldier(24869, "SPARK-001", 7, "Spark", char_t="SparkSoldier"),                     # Robotic
    soldier(451, "Karin Karlsen", 2, "PsiOperative", hq="eStatus_PsiTraining"),        # IsActive(true)
]
STAFF = [staff(3170, "Ludmila"), staff(482, "Tygan", assignable="0", extra="|head=1"),
         staff(2280, "Maxim", kind="engineer")]
SCIENTIST = covert(86307, "高等教育", "CovertAction_RecruitScientist", fac="圣殿骑士", fac_t="Faction_Templars",
                   hours=190, days=8, reward="科学家")
SABOTAGE = covert(86265, "破坏行动", "CovertAction_RemoveDoom", hours=140, days=6, reward="化身-2",
                  risks="士兵受伤: 中等, 士兵被俘: 中等",
                  risks_t="CovertActionRisk_SoldierWounded:1,CovertActionRisk_SoldierCaptured:1",
                  extra="|risk_up=士兵被俘:天选者知识|risk_up_t=CovertActionRisk_SoldierCaptured:chosen")
HUNT = covert(6120, "进入炼狱", "CovertAction_RevealChosenStronghold", fac="散兵", fac_t="Faction_Skirmishers",
              hours=192, days=8, reward="侵入要塞")
INFLUENCE = covert(6200, "引蛇出洞", "CovertAction_RevealChosenStrengths", status="influence_required",
                   fac="圣殿骑士", fac_t="Faction_Templars", extra="|req_influence=受尊敬")
C_A = [SCIENTIST, slot(86307, 0, reward="意志 +5", reward_t="Reward_StatBoostWill"),
       cost(86307, "10 超铀水晶", "EleriumDust:10"),
       SABOTAGE, slot(86265, 0, "士兵 [中士+]", extra="|min_rank=3", cands="433,543", reward="晋升", reward_t="Reward_RankUp"),
       slot(86265, 1, reward="命中 +4", reward_t="Reward_StatBoostAim"),
       cost(86265, "25 补给", "Supplies:25", removes="士兵被俘"),
       HUNT, slot(6120, 0, "士兵 [少校+]", extra="|min_rank=6", cands=""), slot(6120, 1),
       slot(6120, 2, "科学家", req=False, kind="scientist", slot_t="CovertActionScientistStaffSlot", cands="3170",
            reward="规避风险： 士兵受伤", reward_t="Reward_DecreaseRisk"),
       INFLUENCE]
RESISTANCE = ["RES_NETWORK|contacts=5/7|contact_researched=1|outpost_researched=1|month_end_h=430"
              "|covert_started_this_month=0"]
CHOSEN = [u("CHOSEN|chosen_id=360|known=1|chosen=Fal|class=刺客|chosen_t=Chosen_Assassin|knowledge_pct=81"
            "|rival_faction=死神|rival_faction_t=Faction_Reapers"),
          u("RULES|rank_names=新兵,二等兵,下士,中士,中尉,上尉,少校,上校")]


class CovertTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="xse_covert_test_"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def run_tool(self, lines, visibility="player"):
        path = self.dir / "Launch.log"
        path.write_bytes(log_text(lines).encode("utf-8"))
        return xc.covert_text(log_path=str(path), visibility=visibility)

    def scene(self, covert_lines=C_A, **kw):
        args = dict(soldiers=SOLDIERS, staff_lines=STAFF, resistance=RESISTANCE, threats=CHOSEN)
        args.update(kw)
        return body(self.run_tool(export(covert_lines, **args)))

    def test_c_a_scene(self):
        out = self.scene()
        win = fields(rec(out, "CV_WIN")[0])
        self.assertEqual(win["now"], "2035-09-08")
        self.assertEqual(win["month_end_h"], "430")
        self.assertEqual(win["busy"], "none")
        self.assertEqual(win["ring"], "未建")
        self.assertEqual(win["started_this_month"], "0")
        self.assertEqual(win["can_start"], "1")
        self.assertEqual(win["starts_left"], "1")   # No Ring: one start per month.
        cv = {fields(x)["id"]: fields(x) for x in rec(out, "CV")}
        self.assertEqual(cv["86307"]["t"], "CovertAction_RecruitScientist")
        self.assertEqual(cv["86307"]["faction"], "圣殿骑士")   # fac_* keys mean alien facilities
        self.assertEqual(cv["86307"]["risk"], "受伤:中")
        self.assertEqual(cv["86265"]["risk"], "受伤:中,被俘:中")
        self.assertEqual(cv["86265"]["raised_by"], "刺客(知识81)")
        self.assertNotIn("stays", cv["86265"])
        costs = {fields(x)["id"]: fields(x) for x in rec(out, "CV_COST")}
        self.assertEqual(costs["86307"], {"id": "86307", "cost": "10 超铀水晶", "removes": "受伤"})
        self.assertEqual(costs["86265"]["removes"], "被俘")
        slots = rec(out, "CV_SLOT")
        self.assertEqual([x for x in slots if "id=86265|" in x], ["CV_SLOT|id=86265|req=中士+|personal=晋升",
                                                                "CV_SLOT|id=86265|req=士兵|personal=命中+4"])
        self.assertIn("CV_SLOT|id=86307|req=士兵|personal=意志+5", slots)
        self.assertFalse([x for x in slots if "id=6120|" in x])   # Blocked actions get one CV_BLOCK line only.
        pools = {fields(x)["req"]: fields(x) for x in rec(out, "CV_POOL")}
        # The game's lists (CA_STAFF.candidates), without est; always first name#id, however many.
        # 中士+ is part of 士兵: the larger pool names it in incl and lists only the others.
        self.assertEqual(pools["士兵"], {"req": "士兵", "ok": "4", "incl": "中士+", "ids": "Karin#451,Jamie#445"})
        self.assertEqual(pools["中士+"]["ids"], "Tom#433,Valentina#543")   # first name#id
        self.assertEqual(pools["科学家"]["ids"], "Ludmila#3170")
        block = {fields(x)["id"]: fields(x) for x in rec(out, "CV_BLOCK")}
        self.assertEqual(block["6200"]["why"], "影响力:受尊敬")
        # Only Adam (tired) and Harald (injured) are 少校+. The rank name comes from RULES.rank_names.
        self.assertEqual(block["6120"]["why"], "军衔:少校+")
        self.assertEqual(block["6120"]["ok"], "0")
        self.assertNotIn("6120", cv)
        res = fields(rec(out, "CV_RES")[0])
        self.assertEqual(res["cost_all"], "10 超铀水晶,25 补给")   # names as the CN client's cost text
        self.assertEqual((res["supplies"], res["elerium"]), ("30", "93"))
        self.assertNotIn("short", res)
        self.assertEqual(rec(out, "CV_LEVER"), [])

    def test_short_and_afford(self):
        lines = [SCIENTIST, slot(86307, 0), cost(86307, "25 补给", "Supplies:25", afford="0"),
                 SABOTAGE, slot(86265, 0), cost(86265, "25 补给", "Supplies:25")]
        out = self.scene(covert_lines=lines, supplies=30)
        self.assertEqual(fields(rec(out, "CV_COST")[0])["afford"], "0")
        self.assertNotIn("afford", fields(rec(out, "CV_COST")[1]))
        self.assertEqual(fields(rec(out, "CV_RES")[0])["short"], "20 补给")

    def test_started_this_month(self):
        """Without the Ring, RES_NETWORK.covert_started_this_month=1 means no start until the refresh."""
        net = ["RES_NETWORK|contacts=5/7|contact_researched=1|outpost_researched=1|month_end_h=430"
               "|covert_started_this_month=1"]
        win = fields(rec(self.scene(resistance=net), "CV_WIN")[0])
        self.assertEqual((win["started_this_month"], win["can_start"], win["starts_left"]), ("1", "0", "0"))
        # The event-list prompt is not read: only the RES_NETWORK field counts.
        events = [u("EVENT|pos=1|text=选择行动|kind=resistance|hours=-1|prompt=1")]
        win = fields(rec(self.scene(resistance=net, events=events), "CV_WIN")[0])
        self.assertEqual((win["started_this_month"], win["can_start"]), ("1", "0"))

    def test_ambush_safeguard(self):
        """ambush_safe_h is on CV_WIN only while the safeguard runs; 0 still means protected."""
        self.assertNotIn("ambush_safe_h", fields(rec(self.scene(), "CV_WIN")[0]))
        for h in ("300", "0"):
            net = [RESISTANCE[0] + f"|ambush_safe_h={h}"]
            text = self.run_tool(export(C_A, soldiers=SOLDIERS, staff_lines=STAFF, resistance=net, threats=CHOSEN))
            self.assertEqual(fields(rec(body(text), "CV_WIN")[0])["ambush_safe_h"], h)
            self.assertNotIn("# not shown in the game UI", text)   # reports name no uiHidden fields

    def test_ring_busy_and_fit(self):
        """Ring built: no monthly limit; actions start one after another while before the refresh."""
        busy = covert(93440, "英雄的礼遇", "CovertAction_RecruitExtraFactionSoldier", status="in_progress",
                      hours=101, days=5)
        lines = [busy, u("CA_STAFF|action_id=93440|slot=0|required=1|type=soldier"
                         "|slot_t=CovertActionSoldierStaffSlot|unit=x|unit_id=883"),
                 covert(1, "a", "CovertAction_GatherIntel", status="blocked", hours=80), slot(1, 0),
                 covert(2, "b", "CovertAction_GatherIntel", status="blocked", hours=84), slot(2, 0),
                 covert(3, "c", "CovertAction_GatherIntel", status="blocked", hours=90), slot(3, 0),
                 covert(4, "d", "CovertAction_GatherIntel", status="blocked", hours=94), slot(4, 0)]
        rooms = ["ROOM|room_id=372|map=4|row=0|state=facility|facility=r|facility_t=ResistanceRing",
                 "R_STAFF|room_id=372|kind=facility|slot=0|type=engineer|slot_t=ResistanceRingStaffSlot"
                 "|unit=Raul|unit_id=17906"]
        net = ["RES_NETWORK|contacts=5/7|contact_researched=1|outpost_researched=1|month_end_h=386"]
        out = self.scene(covert_lines=lines, rooms=rooms, resistance=net)
        win = fields(rec(out, "CV_WIN")[0])
        self.assertEqual((win["busy_id"], win["busy_h"], win["can_start"], win["free_h"]), ("93440", "101", "0", "285"))
        self.assertNotIn("ring", win)
        self.assertEqual(win["starts_left"], "4")   # Starts at 101, 181, 265, 355 < 386.
        self.assertEqual(len(rec(out, "CV")), 4)
        self.assertEqual(rec(out, "CV_LEVER"), [])   # Ring staffed: nothing to do.
        # Ring slot empty with an engineer to put in: one lever line with durations after.
        rooms[1] = ("R_STAFF|room_id=372|kind=facility|slot=0|type=engineer|slot_t=ResistanceRingStaffSlot"
                    "|empty=1|candidates=2280")
        lever = fields(rec(self.scene(covert_lines=lines, rooms=rooms, resistance=net), "CV_LEVER")[0])
        self.assertEqual(lever["kind"], "ring")
        self.assertEqual(lever["ids"], "Maxim#2280")
        self.assertEqual(lever["d_after"], "93440:3,1:3,2:3,3:3,4:3")   # int(101*0.667)=67h -> 3 days
        self.assertEqual(lever["est"], "1")

    def test_ring_slot_empty_without_engineer(self):
        """An empty Ring slot with nobody to put in is not a lever."""
        rooms = ["ROOM|room_id=372|map=4|row=0|state=facility|facility=r|facility_t=ResistanceRing",
                 "R_STAFF|room_id=372|kind=facility|slot=0|type=engineer|slot_t=ResistanceRingStaffSlot"
                 "|empty=1|candidates="]
        self.assertEqual(rec(self.scene(rooms=rooms), "CV_LEVER"), [])

    def test_blocked_with_influence_and_game_candidates(self):
        """An action that lacks influence while another runs goes to CV_BLOCK; an empty game list blocks."""
        busy = covert(9, "x", "CovertAction_GatherIntel", status="in_progress", hours=50)
        lines = [busy, covert(6200, "引蛇出洞", "CovertAction_RevealChosenStrengths", status="blocked",
                              extra="|req_influence=受尊敬"), slot(6200, 0),
                 SCIENTIST, slot(86307, 0, "士兵 [少校+]", extra="|min_rank=6", cands="")]
        block = {fields(x)["id"]: fields(x) for x in rec(self.scene(covert_lines=lines), "CV_BLOCK")}
        self.assertEqual(block["6200"]["why"], "影响力:受尊敬")
        self.assertEqual(block["86307"], {"id": "86307", "n": "高等教育", "why": "军衔:少校+", "ok": "0"})
        # Without RULES.rank_names the rank is given by number; a class requirement goes first.
        lines[-1] = slot(86307, 0, "散兵 [少校+]", extra="|min_rank=6|req_class_t=Skirmisher", cands="")
        block = {fields(x)["id"]: fields(x) for x in rec(self.scene(covert_lines=lines, threats=CHOSEN[:1]),
                                                         "CV_BLOCK")}
        self.assertEqual(block["86307"]["why"], "军衔:散兵 6+")

    def test_risk_level_shown_lower(self):
        """COVERT.level_stale=1: the UI still shows an older, lower risk level."""
        lines = [covert(5, "a", "CovertAction_GatherIntel", extra="|level_stale=1"), slot(5, 0)]
        text = self.run_tool(export(lines, soldiers=SOLDIERS, resistance=RESISTANCE, threats=CHOSEN))
        cv = fields(rec(body(text), "CV")[0])
        self.assertEqual(cv["risk_ui"], "偏低")
        self.assertNotIn("level_stale", cv)
        self.assertNotIn("# not shown in the game UI", text)   # reports name no uiHidden fields

    def test_guardian_angels_only_when_actionable(self):
        ambush = covert(5, "a", "CovertAction_GatherIntel", extra="|ambush=1",
                        risks="士兵受伤: 中等, 伏击: 低",
                        risks_t="CovertActionRisk_SoldierWounded:1,CovertActionRisk_Ambush:0")
        hand = [u("R_HAND|card=重重护卫|card_t=ResCard_GuardianAngels|card_faction_t=Faction_Reapers|summary=s")]
        out = self.scene(covert_lines=[ambush, slot(5, 0)], resistance=RESISTANCE + hand)
        self.assertEqual(fields(rec(out, "CV")[0])["risk"], "受伤:中,伏击:低")
        lever = fields(rec(out, "CV_LEVER")[0])
        self.assertEqual((lever["kind"], lever["t"], lever["ids"]), ("card", "ResCard_GuardianAngels", "5"))
        self.assertEqual((lever["when"], lever["month_end_h"]), ("月末换命令卡时", "430"))   # hours until then
        slotted = [u("R_ORDER|column=Faction_Reapers|slot=0|card=重重护卫|card_t=ResCard_GuardianAngels")]
        self.assertEqual(rec(self.scene(covert_lines=[ambush, slot(5, 0)], resistance=RESISTANCE + slotted),
                             "CV_LEVER"), [])
        no_ambush = covert(5, "a", "CovertAction_GatherIntel")
        self.assertEqual(rec(self.scene(covert_lines=[no_ambush, slot(5, 0)], resistance=RESISTANCE + hand),
                             "CV_LEVER"), [])

    def test_game_candidates_are_used(self):
        """The CA_STAFF candidates list is shown as the game gives it, without est; bond pairs keep id+id."""
        lines = [SCIENTIST, slot(86307, 0, cands="469,457")]
        out = self.scene(covert_lines=lines)
        pool = fields(rec(out, "CV_POOL")[0])
        self.assertEqual(pool["ids"], "Adam#469,Harald#457")
        self.assertNotIn("est", pool)
        lines = [SCIENTIST, slot(86307, 0, "结对", slot_t="CovertActionFormSoldierBondStaffSlot", cands="433+543")]
        pool = fields(rec(self.scene(covert_lines=lines), "CV_POOL")[0])
        self.assertEqual(pool["ids"], "Tom#433+Valentina#543")

    def test_same_people_share_one_pool(self):
        """Slot kinds whose game lists hold the same people share one CV_POOL line; every req label is on
        exactly one pool line, so a CV_SLOT req finds its pool."""
        lines = [SCIENTIST, slot(86307, 0, "士兵 [中士+]", extra="|min_rank=3", cands="433,543"),
                 slot(86307, 1, cands="543,433"),
                 SABOTAGE, slot(86265, 0, "士兵 [少校+]", extra="|min_rank=6", cands="433"), slot(86265, 1, cands="433")]
        out = self.scene(covert_lines=lines)
        pools = [fields(x) for x in rec(out, "CV_POOL")]
        # Smallest pool first; the larger one names it in incl and lists only the others.
        self.assertEqual(pools, [{"req": "少校+,士兵#2", "ok": "1", "ids": "Tom#433"},
                                 {"req": "中士+,士兵", "ok": "2", "incl": "少校+", "ids": "Valentina#543"}])
        labels = [r for p in pools for r in p["req"].split(",")]
        self.assertEqual(len(labels), len(set(labels)))
        for s in rec(out, "CV_SLOT"):
            self.assertIn(fields(s)["req"], labels)
        self.assertIn("CV_SLOT|id=86265|req=士兵#2", out)

    def test_short_keys(self):
        """Every key the report writes is a shared short key (xse_report.SHORT_KEYS)."""
        rooms = ["ROOM|room_id=372|map=4|row=0|state=facility|facility=r|facility_t=ResistanceRing",
                 "R_STAFF|room_id=372|kind=facility|slot=0|type=engineer|slot_t=ResistanceRingStaffSlot"
                 "|empty=1|candidates=2280"]
        ambush = covert(5, "a", "CovertAction_GatherIntel", extra="|ambush=1",
                        risks="伏击: 低", risks_t="CovertActionRisk_Ambush:0")
        hand = [u("R_HAND|card=重重护卫|card_t=ResCard_GuardianAngels|card_faction_t=Faction_Reapers|summary=s")]
        stale = covert(6, "b", "CovertAction_GatherIntel", extra="|level_stale=1")
        for kw in ({}, {"rooms": rooms}, {"covert_lines": C_A + [ambush, slot(5, 0), stale, slot(6, 0)],
                                         "resistance": [RESISTANCE[0] + "|ambush_safe_h=3"] + hand}):
            keys = {p.split("=", 1)[0] for line in self.scene(**kw) for p in line.split("|")[1:]}
            self.assertLessEqual(keys, set(xr.SHORT_KEYS))

    def test_optional_slots_and_golden_path(self):
        lines = [HUNT, slot(6120, 0), slot(6120, 1, "散兵", req=False, extra="|req_class_t=Skirmisher", cands="",
                                           reward="规避风险： 士兵受伤", reward_t="Reward_DecreaseRisk"),
                 slot(6120, 2, "科学家", req=False, kind="scientist", slot_t="CovertActionScientistStaffSlot",
                      cands="3170", reward="规避风险： 士兵受伤", reward_t="Reward_DecreaseRisk")]
        out = self.scene(covert_lines=lines)
        self.assertEqual(fields(rec(out, "CV")[0])["stays"], "1")   # Golden path: not removed at the refresh.
        self.assertEqual(rec(out, "CV_SLOT"), ["CV_SLOT|id=6120|req=士兵",
                                               "CV_SLOT|id=6120|req=散兵|removes=受伤|opt=1|ok=0",
                                               "CV_SLOT|id=6120|req=科学家|removes=受伤|opt=1"])
        self.assertEqual([fields(x)["req"] for x in rec(out, "CV_POOL")], ["科学家", "士兵"])   # smallest first

    def test_no_covert_and_visibility(self):
        out = body(self.run_tool(export([], soldiers=SOLDIERS)))
        self.assertEqual(out, ["CV|cnt=0"])
        with self.assertRaises(xq.XseError):
            self.run_tool(export(C_A), visibility="bogus")

    def test_missing_optional_records(self):
        """Only COVERT records: no crash, fields without data are left out."""
        out = body(self.run_tool(export([SCIENTIST])))
        win = fields(rec(out, "CV_WIN")[0])
        self.assertNotIn("month_end_h", win)
        self.assertEqual(len(rec(out, "CV")), 1)

    def test_cap_drops_template_names(self):
        lines = []
        for i in range(35):
            lines += [covert(100 + i, f"行动{i}", "CovertAction_BreakthroughTech", reward="很长的奖励名字" * 2),
                      slot(100 + i, 0, reward="闪避 +10", reward_t="Reward_StatBoostDodge"), slot(100 + i, 1)]
        text = self.run_tool(export(lines, soldiers=SOLDIERS, resistance=RESISTANCE))
        self.assertIn("# t= left out", text)
        self.assertNotIn("|t=", "\n".join(rec(body(text), "CV")))
        self.assertIn("more actions left out", text)
        self.assertLessEqual(len(text), xc.CAP)
        self.assertNotIn("CV|id=134|", text)
        self.assertIn("CV|id=100|", text)

    def test_real_logs_cap(self):
        paths = [p for p in os.environ.get("XSE_COVERT_LOGS", "").split(os.pathsep) if p]
        if not paths:
            self.skipTest("set XSE_COVERT_LOGS to real Launch.log paths")
        for p in paths:
            with self.subTest(log=p):
                for vis in ("player", "all"):
                    text = xc.covert_text(log_path=p, visibility=vis)
                    self.assertLessEqual(len(text), xc.CAP)


if __name__ == "__main__":
    unittest.main()
