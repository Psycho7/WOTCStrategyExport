"""Tests for tools/xse_timeline.py (FORMAT.md, 时间线), using only the standard library.

Run with:
    uv run python -m unittest discover -s tools/tests -p "test_*.py"

Test logs are written to a temporary folder. Set XSE_TIMELINE_LOGS to real Launch.log paths
(separated by os.pathsep) to also check the length cap on real exports.
"""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "tests")]

import xse_query as xq  # noqa: E402
import xse_report as xr  # noqa: E402
import xse_timeline as tl  # noqa: E402
from test_xse_query import scan_export  # noqa: E402

V = xq.load_spec()["version"]
CAP = 2300
RULES = ("RULES|kn_month=4|kn_capture=20|kn_extract=10|kn_retaliation=15|kn_levels=24,49,74,99,100"
         "|fac_doom_h=950-1050|fortress_doom_h=336-336|fac_doom_add=1:75,2:25|doom_accel=0.5"
         "|fac_build_first_d=40-44|fac_build_d=27-29|lose_h=273-367|chosen_gap=3|fortress_doom_add=1:100"
         "|fac_destroy_h=672|fac_max=5|de_doom=DarkEvent_MinorBreakthrough:1,DarkEvent_MajorBreakthrough:2"
         "|de_fac_cut_d=14|fac_start_doom=1:75,2:25|doom_grace_h=72|month_h=504-504|sabotage_doom=1|hunt_steps=3"
         "|rank_names=新兵,二等兵,下士,中士,中尉,上尉,少校,上校")


def without_rule(key):
    """Return RULES without one field."""
    return "|".join(p for p in RULES.split("|") if not p.startswith(key + "="))


def u(s):
    """Escape non-ASCII text the way the exporter does (\\uXXXX)."""
    return "".join(c if ord(c) < 128 else "\\u%04X" % ord(c) for c in s)


def soldier(sid, name, rank, rank_n, cls, cls_t, status="可供使用", n="", unit="", hq="eStatus_Active",
            mental="准备", mental_t="eMentalState_Ready", can_deploy="1", extra=""):
    cd = f"|can_deploy={can_deploy}" if can_deploy is not None else ""   # captured soldiers have none
    return u(f"SOLDIER|id={sid}|name={name}|nick=|rank={rank}|rank_n={rank_n}|class={cls}|class_t={cls_t}"
             f"|char_t=Soldier|status={status}|status_n={n}|status_unit={unit}|hq_status={hq}{cd}"
             f"|mental={mental}|mental_t={mental_t}|will=40/40|hp=5/5|aim=70|mob=12|def=0|dodge=0|hack=0"
             f"|psi=0|in_squad=0|util_slots=1|util_used=0|pcs_slots=1|armor=0{extra}")


SOLDIERS = [
    soldier(428, "Tracy Weaver", "少校", 6, "死神", "Reaper"),
    soldier(883, "Rosa Martinez", "上尉", 5, "游侠", "Ranger", "执行隐秘行动中", 5, "天", "eStatus_CovertAction",
            can_deploy="0"),
    soldier(6134, "Dyeinda Dourde", "下士", 2, "散兵", "Skirmisher", "执行隐秘行动中", 5, "天",
            "eStatus_CovertAction", can_deploy="0"),
    soldier(24869, "SPARK-001", "英雄", 7, "SPARK", "Spark", "受伤", 1, "天", "eStatus_Healing"),
    soldier(457, "Harald Larsen", "上校", 7, "游侠", "Ranger", "疲惫", 3, "天", mental="疲惫",
            mental_t="eMentalState_Tired", extra="|will_rec_h=50"),
    soldier(469, "Adam Taylor", "上校", 7, "神枪手", "Sharpshooter", "动摇", 5, "天", mental="动摇",
            mental_t="eMentalState_Shaken", can_deploy="0", extra="|will_rec_h=120"),
    soldier(519, "Callia Manikas", "少校", 6, "榴弹兵", "Grenadier", "受伤", 3, "天", "eStatus_Healing",
            mental="疲惫", mental_t="eMentalState_Tired", can_deploy="0", extra="|will_rec_h=200"),
    soldier(53689, "Boris Bogdanov", "中尉", 4, "专家", "Specialist", extra="|captured=1|captor=K|captor_t=Chosen_Warlock"
            "|captor_id=361"),
]


CHOSEN_360 = ("CHOSEN|chosen_id=360|known=1|chosen=Fal|class=刺客|chosen_t=Chosen_Assassin|knowledge_pct=81"
              "|action=报复行动|action_t=ChosenAction_Retribution|hunt_stage=3|rival_faction=死神"
              "|rival_faction_t=Faction_Reapers|appear_pct=50|missions_since=2|kn_level=3|kn_score=81|kn_delta=0")
CHOSEN_361 = ("CHOSEN|chosen_id=361|known=1|chosen=Kon|class=术士|chosen_t=Chosen_Warlock|knowledge_pct=59"
              "|action=训练|action_t=ChosenAction_Training|hunt_stage=2|rival_faction=散兵"
              "|rival_faction_t=Faction_Skirmishers|kn_level=2|kn_score=59|kn_delta=0")


def export(seq=1, avatar="AVATAR|doom=5/12|new_facility_weeks=1|retaliation_weeks=2|facility_doom_h=900"
           "|fortress_doom_h=100", rules=RULES, soldiers=None, extra_threats=(), dark=(), chosen=(CHOSEN_360, CHOSEN_361),
           network=True):
    soldiers = SOLDIERS if soldiers is None else soldiers
    body = [
        f"BEGIN|v={V}|seq={seq}|trigger=geoscape_open|date=2035-09-15T18:21|history=1|realtime=1|load=1"
        "|load_kind=save|rewind=0|campaign_changed=0|screen=UIStrategyMap",
        "CAMPAIGN|campaign=c|difficulty=d",
        "SECTION|name=resources|count=1",
        "RESOURCES|supplies=89|monthly_supplies=175|intel=170|alloys=101|elerium=83|elerium_cores=0|ability_points=1"
        "|scientists=1|engineers=2|power=1/2|power_state=x|modular_weapons=0|reuse_upgrades=0|reuse_pcs=0"
        "|can_cure_traits=0",
        f"SECTION|name=soldiers|count={len(soldiers)}", *soldiers,
        "SECTION|name=staff|count=2",
        u("STAFF|id=2280|name=Max|type=engineer|char_t=Engineer|skill=5|status=available|status_text=x|assignable=1"),
        u("STAFF|id=481|name=Lily|type=engineer|char_t=HeadEngineer|skill=5|status=available|status_text=x"
          "|assignable=0|head=1"),
        "SECTION|name=missions|count=5",
        u("MISSION|id=856|source=s|source_t=MissionSource_Final|mission=突袭外星人要塞|mission_t=m|op=o|region=r"
          "|region_t=WorldRegion_X|difficulty=d|reward=|can_launch=0|squad_max=6|locked=1"),
        u("MISSION|id=85564|source=s|source_t=MissionSource_AlienNetwork|mission=破坏外星人设施|mission_t=m|op=o"
          "|region=东欧|region_t=WorldRegion_EastEurope|difficulty=d|reward=|can_launch=1|squad_max=6"),
        u("MISSION|id=50356|source=s|source_t=MissionSource_AlienNetwork|mission=破坏外星人设施|mission_t=m|op=o"
          "|region=南非|region_t=WorldRegion_SouthAfrica|difficulty=d|reward=|can_launch=0|squad_max=6|locked=1"),
        u("MISSION|id=859|source=s|source_t=MissionSource_ChosenStronghold|mission=突袭天选者要塞|mission_t=m|op=o"
          "|region=r|region_t=WorldRegion_Y|difficulty=d|reward=|can_launch=1|squad_max=6"),
        u("M_CHOSEN|id=859|chosen=Fal|class=刺客|chosen_t=Chosen_Assassin"),
        u("MISSION|id=861|source=s|source_t=MissionSource_ChosenStronghold|mission=突袭天选者要塞|mission_t=m|op=o"
          "|region=r|region_t=WorldRegion_Z|difficulty=d|reward=|can_launch=0|squad_max=6|locked=1"),
        u("M_CHOSEN|id=861|chosen=Kon|class=术士|chosen_t=Chosen_Warlock"),
        "SECTION|name=research|count=0",
        "RESEARCH|science=10|shadow_chamber=1",
        u("R_PROJECT|list=shadow|tech=天选者情报|tech_t=ShadowT|paused=0|hours=60|pct=10"),
        "SECTION|name=proving_ground|count=2",
        u("PG_QUEUE|pos=1|tech=实验榴弹|tech_t=ExperimentalGrenade|hours=30|pct=50"),
        u("PG_QUEUE|pos=2|tech=实验弹药|tech_t=ExperimentalAmmo|hours=90"),
        "SECTION|name=facilities|count=2",
        u("ROOM|room_id=378|map=7|row=1|state=facility|facility=训练中心|facility_t=RecoveryCenter"),
        u("ROOM|room_id=380|map=8|row=1|state=facility|facility=医务室|facility_t=AdvancedWarfareCenter"),
        "R_STAFF|room_id=378|kind=facility|slot=0|type=soldier|slot_t=AWCSoldierStaffSlot|empty=1|candidates=428,457",
        "R_STAFF|room_id=378|kind=facility|slot=1|type=soldier|slot_t=RecoveryCenterBondStaffSlot|empty=1|candidates=",
        "R_STAFF|room_id=380|kind=facility|slot=0|type=soldier|slot_t=InfirmarySoldierStaffSlot|empty=1|candidates=",
        "SECTION|name=resistance|count=5",
        u("REGION|region_id=1|region=新北极|region_t=WorldRegion_A|continent_id=9|level=outpost|linked=2"),
        u("REGION|region_id=2|region=东非|region_t=WorldRegion_EastAfrica|continent_id=9|level=unlocked|linked=1,3"
          "|next=contact|cost=60 情报|cost_t=Intel:60"),
        u("REGION|region_id=3|region=南非|region_t=WorldRegion_SouthAfrica|continent_id=9|level=unlocked|linked=2"),
        u("FACTION|faction_id=356|known=1|faction=死神|faction_t=Faction_Reapers|hero_class=死神"
          "|hero_class_t=Reaper"),
        u("FACTION|faction_id=357|known=1|faction=散兵|faction_t=Faction_Skirmishers|hero_class=散兵"
          "|hero_class_t=Skirmisher"),
        *(["RES_NETWORK|contacts=5/7|contact_researched=1|outpost_researched=1|month_end_h=283"] if network else []),
        u("R_ORDER|column=Faction_Skirmishers|slot=0|card=破坏行动|card_t=ResCard_Sabotage"),
        "SECTION|name=covert_actions|count=2",
        u("COVERT|action_id=93440|status=in_progress|faction=死神|faction_t=Faction_Reapers|objective=o|action=英雄的礼遇"
          "|action_t=CovertAction_RecruitExtraFactionSoldier|hours=101|days=5|location=l|cost=|cost_t=|afford=1"),
        "CA_STAFF|action_id=93440|slot=0|required=1|type=soldier|slot_t=S|unit_id=883",
        "CA_STAFF|action_id=93440|slot=1|optional=1|type=soldier|slot_t=S|unit_id=6134",
        u("COVERT|action_id=6120|status=blocked|faction=散兵|faction_t=Faction_Skirmishers|objective=o|action=进入炼狱"
          "|action_t=CovertAction_RevealChosenStronghold|hours=192|days=8|location=l|cost=|cost_t=|afford=1"
          "|can_begin=0"),
        "CA_STAFF|action_id=6120|slot=0|required=1|type=soldier|slot_t=S|min_rank=6",
        "SECTION|name=threats|count=4",
        avatar,
        "DOOM_SOURCE|mission_id=856|source_t=MissionSource_Final|region=r|doom=1",
        u("DOOM_SOURCE|mission_id=85564|source_t=MissionSource_AlienNetwork|region=东欧|doom=2"),
        u("DOOM_SOURCE|mission_id=50356|source_t=MissionSource_AlienNetwork|region=南非|doom=2"),
        *[u(d) for d in dark],
        *[u(c) for c in chosen],
        "CHOSEN|chosen_id=362|known=0",
        *([rules] if rules else []),
        *extra_threats,
        "SECTION|name=events|count=0",
    ]
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


def log_text(*bodies):
    lines = ["Log: Log file open, 12/17/26 11:00:00", "Init: synthetic"]
    lines += [f"[0006.{i:02d}] XSE: XSE|{b}" for i, b in enumerate(bodies)]
    return "\r\n".join(lines) + "\r\n"


def lines(text, rtype):
    return [l for l in text.splitlines() if l.startswith(rtype + "|")]


def one(text, rtype):
    found = lines(text, rtype)
    assert len(found) == 1, (rtype, found)
    return found[0]


def fields(line):
    return dict(p.split("=", 1) for p in line.split("|")[1:])


class FullMinTest(unittest.TestCase):
    """full_min_hours: every timer at its earliest, every roll at its maximum."""

    def kw(self, **over):
        k = dict(fac_first=0, fac_iv=950, fac_add=2, fort_first=None, fort_iv=336, fort_add=1,
                 build_first=None, build_iv=648, room=0, start_add=2)
        k.update(over)
        return k

    def test_facility_ticks_only(self):
        # 2 + 2 at 0, 950, 1900, 2850, 3800 -> 12 at the fifth tick.
        self.assertEqual(tl.full_min_hours(2, 12, **self.kw()), 3800)

    def test_fortress_and_builds(self):
        h = tl.full_min_hours(8, 12, **self.kw(fac_first=None, fort_first=10, build_first=20, room=1))
        # No facility now: the facility timer starts at the build (20 + 950). 9 at 10, 11 at 20, 12 at 346.
        self.assertEqual(h, 346)
        h = tl.full_min_hours(6, 12, **self.kw(fac_first=None, build_first=20, room=1))
        # 8 at 20 (build), then facility ticks: 10 at 970, 12 at 1920.
        self.assertEqual(h, 1920)

    def test_build_brings_facility_timer_forward(self):
        # BuildFacilityAction: UpdateFacilityDoomHours(true) keeps the lower of the timer and a new interval.
        # 10 at 100 (build), the facility timer moves from 1600 to 100 + 950 = 1050: 12 at 1050.
        self.assertEqual(tl.full_min_hours(8, 12, **self.kw(fac_first=1600, build_first=100, room=1)), 1050)

    def test_builds_stop_at_the_cap(self):
        # room=1: one build at 0 (+2), the next one never comes; facility ticks do the rest.
        self.assertEqual(tl.full_min_hours(0, 6, **self.kw(fac_first=None, build_first=0, room=1)), 1900)

    def test_sabotage_at_month_end(self):
        without = tl.full_min_hours(9, 12, **self.kw(fac_first=None, fort_first=0))
        with_card = tl.full_min_hours(9, 12, **self.kw(fac_first=None, fort_first=0), sabotage_at=[100, 604],
                                      sabotage_doom=1)
        self.assertEqual(without, 672)
        self.assertEqual(with_card, 1344)
        # The amount comes from RULES.sabotage_doom.
        self.assertEqual(tl.full_min_hours(9, 12, **self.kw(fac_first=None, fort_first=0), sabotage_at=[100],
                                           sabotage_doom=2), 1344)

    def test_bursts_and_full(self):
        self.assertEqual(tl.full_min_hours(10, 12, **self.kw(fac_first=None), bursts=2), 0)
        self.assertEqual(tl.full_min_hours(12, 12, **self.kw()), 0)

    def test_never(self):
        self.assertIsNone(tl.full_min_hours(0, 12, **self.kw(fac_first=None, fort_first=0), horizon=500))
        self.assertIsNone(tl.full_min_hours(0, 12, **self.kw(fac_first=None)))

    def test_secret_dark_event_tried_as_new_construction(self):
        # One secret event: as a breakthrough (+1) the meter fills at 1000; as New Construction the build
        # comes 336 h earlier (64, then 712) and fills it at 712. full_min keeps the earlier one.
        m = dict(cur=0, mx=4, fac_n=1, accel=1.0, fac_first=1000, fac_iv=950, fac_add=1, fort_first=1000, fort_iv=336,
                 fort_add=1, build_first=400, build_iv=648, start_add=2, fac_max=5, destroy_h=672, bursts=0,
                 secrets=1, secret_doom=1, cut_h=336, cuts=0, sabotage_at=[], sabotage_doom=0, grace=0)
        self.assertEqual(tl.Timeline.full_min(None, m), 712)

    def test_detail_says_what_fills_the_meter(self):
        detail = {}
        h = tl.full_min_hours(8, 12, **self.kw(fac_first=None, fort_first=10, build_first=20, room=1),
                              sabotage_at=[100], sabotage_doom=1, detail=detail)
        # 9 at 10 (fortress), 11 at 20 (build), 10 at 100 (Sabotage), 11 at 346, 12 at 682 (fortress).
        self.assertEqual(h, 682)
        self.assertEqual(detail, {"fac": 0, "fort": 3, "build": 2, "sab": 1})
        m = dict(cur=7, mx=12, fac_n=1, accel=1.0, fac_first=0, fac_iv=950, fac_add=2, fort_first=0, fort_iv=336,
                 fort_add=1, build_first=None, build_iv=648, start_add=2, fac_max=1, destroy_h=672, bursts=1,
                 secrets=1, secret_doom=2, cut_h=336, cuts=0, sabotage_at=[], sabotage_doom=0, grace=0)
        # Now: 7 + breakthrough 1 (amount fixed) + secret taken as the largest breakthrough 2 + facility 2 = 12.
        self.assertEqual(tl.full_min_detail(m), (0, "7+突破1+秘密≤2+设施≤2"))
        self.assertEqual(tl.Timeline.fmt_days(*tl.full_min_detail(m)), "0天(7+突破1+秘密≤2+设施≤2)")

    def test_round_like_unrealscript(self):
        self.assertEqual([tl.round_ue(x) for x in (2.68, 13.4, 0.5, 2.5)], [3, 13, 1, 3])


class TimelineTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="xse_timeline_test_"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def run_tl(self, body, visibility="player", facility=None):
        p = self.dir / "Launch.log"
        p.write_bytes(log_text(*body).encode("utf-8"))
        return tl.timeline_text(log_path=str(p), visibility=visibility, facility=facility)

    def test_scene(self):
        out = self.run_tl(export())
        self.assertTrue(out.startswith("# timeline v=3 | export seq=1"))
        self.assertIn("# after: none", out)
        self.assertLessEqual(len(out), CAP)
        self.assertEqual(one(out, "TL_RES"), "TL_RES|supplies=89|intel=170|alloys=101|elerium=83|elerium_cores=0"
                                             "|monthly=175|deploy=3(疲惫1)")
        # Lab idle (only the shadow chamber runs), PG busy, covert busy; Lily (head) is not an idle engineer;
        # only slots someone can fill count.
        self.assertEqual(one(out, "TL_IDLE"), "TL_IDLE|lab=空|eng=1|slots=训练中心:1")
        ev = lines(out, "TL_EV")
        # The injured SPARK can already deploy, so its healing is no event. Callia heals on day 3 still tired.
        self.assertEqual(ev, [
            "TL_EV|h=30|kind=试验场|n=实验榴弹",
            "TL_EV|h=50|kind=意志|back=Harald#457|deploy=3|est=1",
            "TL_EV|h=60|kind=暗影舱|n=天选者情报",
            "TL_EV|d=3|kind=伤愈|back=Callia#519|deploy=4(疲惫1)|est=1",
            "TL_EV|h=90|kind=试验场|n=实验弹药|free=1",
            "TL_EV|h=101|kind=隐秘行动|id=93440|n=英雄的礼遇|back=Rosa#883,Dyeinda#6134|deploy=6(疲惫1)|est=1",
            "TL_EV|h=120|kind=意志|back=Adam#469|deploy=7(疲惫1)|est=1",
            "TL_EV|h=200|kind=意志|back=Callia#519|deploy=7|est=1",
            "TL_EV|h=283|kind=月末|deploy=7|est=1",
        ])
        # Player: no spoiler timers; facility and fortress may tick now. 5 -> 8 at 0, 10 at 144 (new facility),
        # 9 at 283 (Sabotage), 10 at 336, 11 at 672, 10 at 787, 12 at 792 (next facility) = 33 days.
        self.assertEqual(one(out, "TL_DOOM"), "TL_DOOM|doom=5/12|fort=1|fac_n=2|new_fac_w=1|ret_w=2|sabotage=1"
                                              "|full_min=33天(5+设施≤2+要塞≤3+新设施≤4-破坏2)|est=1")
        self.assertEqual(lines(out, "TL_SRC"), [
            "TL_SRC|id=856|reg=r|doom=1|n=要塞|can_launch=0|locked=1",
            "TL_SRC|id=85564|reg=东欧|doom=2",
            "TL_SRC|id=50356|reg=南非|doom=2|can_launch=0|locked=1|path=东非→南非|cost=180 情报"
            "|est=1",
        ])
        self.assertNotIn("spoiler", out)
        self.assertNotIn("TL_HIT", out)

    def test_missions_and_contacts(self):
        out = self.run_tl(export())
        self.assertEqual(lines(out, "TL_MIS"), [
            "TL_MIS|id=85564|n=破坏外星人设施|source_t=MissionSource_AlienNetwork|reg=东欧",
            "TL_MIS|id=859|n=突袭天选者要塞|source_t=MissionSource_ChosenStronghold|reg=r",
            "TL_MIS|locked_n=3",
        ])
        self.assertEqual(one(out, "TL_NET"), "TL_NET|contacts=5/7|contact=东非(60 情报)")
        # A mission that cannot be launched but is not locked keeps its line, with the reason.
        ex = [l.replace("|can_launch=1|squad_max=6", "|can_launch=0|launch_block=X|squad_max=6|expiring=1")
              if l.startswith("MISSION|id=859|") else l for l in export()]
        self.assertIn("|reg=r|exp=1|can_launch=0|launch_block=X", lines(self.run_tl(ex), "TL_MIS")[1])
        ex = [l + "|next_days=5-7|afford=0" if l.startswith("REGION|region_id=2|") else l for l in export()]
        self.assertIn("|contact=东非(60 情报、5-7天、买不起)", one(self.run_tl(ex), "TL_NET"))

    def test_scan_sites(self):
        """scan_export: the Avenger at a supply drop, a region, the black market or a faction HQ."""
        def scan(**kw):
            out = self.run_tl(scan_export(**kw))
            return out, [l for l in lines(out, "TL_EV") if "|kind=扫描|" in l]
        out, ev = scan()
        self.assertEqual(ev, ["TL_EV|h=40|kind=扫描|id=600|n=Drop|rw=50 补给(全部 150 补给、9 天)|est=1"])
        self.assertEqual(one(out, "TL_SCAN"), "TL_SCAN|here=Drop|sites=Rumor#601(Scientist、96h)")
        self.assertNotIn("spoiler", out)
        out, ev = scan(at="region", market="needs_scan")
        self.assertEqual(ev, ["TL_EV|h=50|kind=扫描|id=2|n=Beta(联络)|est=1"])
        self.assertEqual(one(out, "TL_SCAN"), "TL_SCAN|here=Beta|sites=Black Market#610(30h),Drop#600(50 补给、40h；全部 150 补给、9 天)"
                                              ",Rumor#601(Scientist、96h)")
        # On the last scan of a supply drop one scan is all that is left.
        ex = [l.replace("|supplies=150", "|supplies=50") for l in scan_export()]
        self.assertIn("|rw=50 补给|", self.run_tl(ex))
        out, ev = scan(at="faction_hq", market="open")   # A round of intel mode gives intel.
        self.assertEqual(ev, ["TL_EV|h=10|kind=扫描|id=603|n=Reaper HQ|rw=情报|est=1"])
        self.assertIn("|here=Reaper HQ(Intel)|sites=Black Market#610(开放、30h),", one(out, "TL_SCAN"))
        # In the other modes a round gives nothing: no event.
        ex = [l.replace("ResistanceMode_Intel", "ResistanceMode_Build") for l in scan_export(at="faction_hq")]
        self.assertNotIn("kind=扫描", self.run_tl(ex))
        # A contact scan the Avenger left is listed as a site.
        ex = [l + "|scan=contact|scan_hours=50|scan_days=3" if l.startswith("REGION|region_id=2|") else l
              for l in scan_export()]
        self.assertTrue(one(self.run_tl(ex), "TL_SCAN").endswith(",Beta(联络)(50h)"))

    def test_psi_training_and_construction(self):
        def with_lines(extra_soldier, sub, rooms=()):
            ex = export(soldiers=SOLDIERS + [extra_soldier, u(sub)])
            i = ex.index("SECTION|name=soldiers|count=10")
            ex[i] = "SECTION|name=soldiers|count=9"
            j = ex.index("SECTION|name=facilities|count=2")
            ex[j + 1:j + 1] = [u(r) for r in rooms]
            ex[j] = f"SECTION|name=facilities|count={2 + len(rooms)}"
            return ex
        train = "S_PSI_TRAIN|id=451|abil=坚守|abil_t=Sustain|rank_n=4|branch=1|hours=305|days=13"
        op = soldier(451, "Karin K", "占星者", 5, "灵能特战兵", "PsiOperative", hq="eStatus_PsiTraining")
        rooms = ("ROOM|room_id=9|map=1|row=1|state=under_construction|facility=动力中继|facility_t=PowerCore|hours=300",
                 "ROOM|room_id=10|map=2|row=1|state=clearing|feature=外星残骸|feature_t=F|hours=20",
                 "ROOM|room_id=11|map=3|row=1|state=clearing|feature=停工|feature_t=F|hours=-1|paused=1")
        out = self.run_tl(with_lines(op, train, rooms))
        ev = lines(out, "TL_EV")
        self.assertEqual(ev[0], "TL_EV|h=20|kind=挖掘|n=外星残骸")
        # Running work is listed past the month end (283 h) too; this soldier can deploy, so no deploy count.
        self.assertEqual(ev[-3:], ["TL_EV|h=283|kind=月末|deploy=8|est=1", "TL_EV|h=300|kind=建造|n=动力中继",
                                   "TL_EV|h=305|kind=灵能训练|n=坚守|who=Karin#451"])
        self.assertNotIn("停工", out)
        # A rookie in training cannot deploy until it ends.
        rookie = soldier(451, "Karin K", "新兵", 0, "新兵", "Rookie", "训练", 2, "天", "eStatus_PsiTesting",
                         can_deploy="0")
        out = self.run_tl(with_lines(rookie, train.replace("hours=305", "hours=40").replace("abil=坚守", "abil=")))
        self.assertIn("TL_EV|h=40|kind=灵能训练|who=Karin#451|deploy=4(疲惫1)|est=1", out)
        self.assertNotIn("kind=训练", out)

    def test_work_past_the_month_end(self):
        ex = [l.replace("|hours=60|", "|hours=400|").replace("|hours=101|", "|hours=300|") for l in export()]
        ev = lines(self.run_tl(ex), "TL_EV")
        self.assertIn("kind=月末", ev[-3])
        self.assertIn("|h=300|kind=隐秘行动|", ev[-2])
        self.assertIn("|h=400|kind=暗影舱|", ev[-1])
        # Recovery after the month end stays out.
        self.assertNotIn("kind=意志|back=Adam", self.run_tl([l.replace("will_rec_h=120", "will_rec_h=500") for l in ex]))

    def test_promotions_bonds_and_order_slots(self):
        self.assertNotIn("TL_UP", self.run_tl(export()))
        sold = [SOLDIERS[0] + "|can_rank_up=1", "S_COHESION|id=428|mate_id=457|mate=H|level=1|cohesion=9|ready=1",
                "S_COHESION|id=428|mate_id=53689|mate=B|level=0|cohesion=9|ready=1", SOLDIERS[1] + "|perk_available=1",
                *SOLDIERS[2:]]
        ex = export(soldiers=sold)
        ex[ex.index("SECTION|name=soldiers|count=10")] = "SECTION|name=soldiers|count=8"
        # Boris (53689) is captured: that pair cannot bond now.
        self.assertEqual(one(self.run_tl(ex), "TL_UP"), "TL_UP|promo=Tracy#428,Rosa#883|bond_up=Tracy#428+Harald#457(L2)")
        i = next(n for n, l in enumerate(ex) if l.startswith("R_ORDER|"))
        ex.insert(i, "R_ORDER|column=wild|slot=0|empty=1")
        self.assertNotIn("cards=", self.run_tl(ex))   # nothing in hand to fill it with
        ex.insert(i, "R_HAND|card=C|card_t=ResCard_X")
        self.assertIn("|cards=1", one(self.run_tl(ex), "TL_IDLE"))

    def test_chosen(self):
        out = self.run_tl(export())
        ch = lines(out, "TL_CHOSEN")
        # 81 + 4 = 85; one capture 81 + 20 = 101, capped at 100 (one level per month: collector -> raider).
        self.assertEqual(ch[0], "TL_CHOSEN|id=360|n=刺客|know=81(收藏家)|me=85|cap1=100(突袭者)|appear=50"
                                "|act=报复行动|counter=可挡|hunt=3/3|sh=859(可打)|hero_ok=Tracy#428|est=1")
        self.assertEqual(ch[1], "TL_CHOSEN|id=361|n=术士|know=59(哨兵)|me=63|cap1=79(收藏家)|act=训练"
                                "|counter=挡不了|hunt=2/3|hunt_next=6120:8天:少校+|sh=861(锁)"
                                "|hero_out=Dyeinda#6134(执行隐秘行动中101h)|captured=Boris#53689|est=1")
        # hero_out: the time left comes from the covert action the soldier is on (COVERT.hours via
        # CA_STAFF.unit_id), not from the status days.
        self.assertEqual(ch[2], "TL_CHOSEN|id=362|known=0")
        self.assertNotIn("# not shown in the game UI", out)   # reports name no uiHidden fields
        # A defeated Chosen stays only while it still holds a captured soldier.
        out = self.run_tl(export(chosen=(CHOSEN_360, CHOSEN_361 + "|defeated=1")))
        self.assertEqual(lines(out, "TL_CHOSEN")[1], "TL_CHOSEN|id=361|n=术士|defeated=1|captured=Boris#53689")
        out = self.run_tl(export(chosen=(CHOSEN_360 + "|defeated=1", CHOSEN_361)))
        self.assertEqual(len(lines(out, "TL_CHOSEN")), 2)

    def test_appear_held_by_the_gap(self):
        # AVATAR.chosen_missions_since below RULES.chosen_gap (3) is why appear_pct is 0.
        c = CHOSEN_360.replace("appear_pct=50", "appear_pct=0")
        out = self.run_tl(export(avatar="AVATAR|doom=5/12|chosen_missions_since=2", chosen=(c, CHOSEN_361)))
        self.assertIn("|appear=0(距上次天选者出场2个任务，满3个后才可能出场)|", lines(out, "TL_CHOSEN")[0])
        self.assertNotIn("# not shown in the game UI", out)   # reports name no uiHidden fields
        out = self.run_tl(export(avatar="AVATAR|doom=5/12|chosen_missions_since=4", chosen=(c, CHOSEN_361)))
        self.assertIn("|appear=0|", lines(out, "TL_CHOSEN")[0])
        self.assertNotIn("chosen_missions_since", out)   # not used: not listed in the footer
        # Above 0 the counter is not read.
        out = self.run_tl(export(avatar="AVATAR|doom=5/12|chosen_missions_since=0"))
        self.assertIn("|appear=50|", lines(out, "TL_CHOSEN")[0])

    def test_knowledge_cap_follows_kn_level(self):
        # 59 is above the saboteur top (49), but the level is still saboteur until the month end: this month
        # knowledge stops at the sentinel top 74.
        c = CHOSEN_361.replace("|kn_level=2", "|kn_level=1")
        ch = lines(self.run_tl(export(chosen=(CHOSEN_360, c))), "TL_CHOSEN")[1]
        self.assertIn("|know=59(破坏者)|me=63(哨兵)|cap1=74(哨兵)|", ch)
        # The month-end gain clamps this month's delta, not the score: 72 + 4 = 76 is past the sentinel top,
        # and the level is taken from the score, two levels up.
        c = (CHOSEN_361.replace("knowledge_pct=59", "knowledge_pct=72").replace("|kn_level=2", "|kn_level=1")
             .replace("kn_score=59", "kn_score=72"))
        ch = lines(self.run_tl(export(chosen=(CHOSEN_360, c))), "TL_CHOSEN")[1]
        self.assertIn("|know=72(破坏者)|me=76(收藏家)|cap1=74(哨兵)|", ch)
        # At raider a capture stops at the raider top, but the month-end gain does not (only the delta,
        # 0 + 4, is held to 100): 102.
        c = (CHOSEN_360.replace("knowledge_pct=81", "knowledge_pct=98").replace("|kn_level=3", "|kn_level=4")
             .replace("kn_score=81", "kn_score=98"))
        ch = lines(self.run_tl(export(chosen=(c, CHOSEN_361))), "TL_CHOSEN")[0]
        self.assertIn("|know=98(突袭者)|me=102|cap1=100|", ch)

    def test_month_end_clamps_this_months_delta(self):
        # Everything came this month (base 0, delta 47): Clamp(47 + 4, 47, 49) = 49, not 51.
        c = (CHOSEN_361.replace("knowledge_pct=59", "knowledge_pct=47").replace("|kn_level=2", "|kn_level=0")
             .replace("kn_score=59|kn_delta=0", "kn_score=47|kn_delta=47"))
        ch = lines(self.run_tl(export(chosen=(CHOSEN_360, c))), "TL_CHOSEN")[1]
        self.assertIn("|know=47(开始)|me=49(破坏者)|cap1=49(破坏者)|", ch)

    def test_knowledge_compared_on_the_raw_score(self):
        # Raider top 200: the bar shows 50 %, the game compares the score 100 with kn_levels.
        rules = RULES.replace("kn_levels=24,49,74,99,100", "kn_levels=48,98,148,198,200")
        c = CHOSEN_361.replace("kn_score=59", "kn_score=100").replace("knowledge_pct=59", "knowledge_pct=50")
        ch = lines(self.run_tl(export(rules=rules, chosen=(CHOSEN_360, c))), "TL_CHOSEN")[1]
        # me: 100 + 4 = 104 -> 52 %; cap1: 100 + 20 = 120 -> 60 %, both still sentinel (<= 148).
        self.assertIn("|know=50(哨兵)|me=52|cap1=60|", ch)
        # Without the raw score there is nothing to compare: no me or cap1.
        c = CHOSEN_361.replace("|kn_score=59|kn_delta=0", "")
        ch = lines(self.run_tl(export(chosen=(CHOSEN_360, c))), "TL_CHOSEN")[1]
        self.assertIn("|know=59(哨兵)|act=", ch)

    def test_knowledge_scalar(self):
        # Decoys and Deceptions: Round(4 * 0.67) = 3, Round(20 * 0.67) = 13.
        c = CHOSEN_361 + "|kn_scalar=0.67"
        out = self.run_tl(export(chosen=(CHOSEN_360, c)))
        self.assertIn("|know=59(哨兵)|me=62|cap1=72|scalar=0.67|", lines(out, "TL_CHOSEN")[1])
        self.assertNotIn("# not shown in the game UI", out)

    def test_hunt_steps(self):
        # The rank name comes from RULES.rank_names, whoever is in the barracks.
        sold = [s for s in SOLDIERS if "rank_n=6|" not in s]
        self.assertIn("|hunt_next=6120:8天:少校+|", lines(self.run_tl(export(soldiers=sold)), "TL_CHOSEN")[1])
        # Without rank_names the rank is given by number.
        out = self.run_tl(export(rules=without_rule("rank_names")))
        self.assertIn("|hunt_next=6120:8天:军衔6+|", lines(out, "TL_CHOSEN")[1])
        body = [l.replace("action_id=6120|status=blocked", "action_id=6120|status=in_progress") for l in export()]
        self.assertIn("|hunt_next=6120:进行中|", lines(self.run_tl(body), "TL_CHOSEN")[1])

    def test_spoilers_only_with_all(self):
        out = self.run_tl(export(), visibility="all", facility="85564")
        doom = one(out, "TL_DOOM")
        f = fields(doom)
        self.assertEqual((f["fac_h"], f["fort_h"]), ("900", "100"))
        # With the real timers: 6 at 100, 8 at 144, 7 at 283, 8 at 436, 9 at 772, 8 at 787, 10 at 792, 12 at 900.
        self.assertEqual(f["full_min"], "37天(5+设施≤2+要塞≤3+新设施≤4-破坏2)")
        self.assertTrue(doom.endswith("|spoiler=1"))
        # TL_HIT uses the same timers, so it is marked too. 3 -> 2 at 283, 3 at 772 (fort 100+672), 2 at 787,
        # 4 at 816 (build 144+672), 5 at 1108, 4 at 1291, 5 at 1444, 7 at 1464, 9 at 1572 (facility 900+672),
        # 10 at 1780, 9 at 1795, 11 at 2112, 12 at 2116 = 88 days.
        self.assertEqual(one(out, "TL_HIT"), "TL_HIT|id=85564|reg=东欧|rm=2|full_min=88天(3+设施≤2+要塞≤5+新设施≤6-破坏4)"
                                             "|est=1|spoiler=1")
        self.assertIn("# spoilers (the player cannot know these in the game): AVATAR.facility_doom_h", out)

    def test_hit_facility(self):
        out = self.run_tl(export(), facility="85564")
        # Remove 2 (5 -> 3); all timers +672: full at 1680 h = 70 days.
        self.assertEqual(one(out, "TL_HIT"), "TL_HIT|id=85564|reg=东欧|rm=2|full_min=70天(3+设施≤4+要塞≤4+新设施≤4-破坏3)"
                                             "|est=1")
        out = self.run_tl(export(), facility="856")
        self.assertIn("# TL_HIT: 856 不是这份导出里的外星设施任务", out)
        self.assertNotIn("TL_HIT|", out)

    def test_no_rules(self):
        out = self.run_tl(export(rules=None), facility="85564")
        self.assertTrue(one(out, "TL_DOOM").endswith("|full_min=不可算(缺RULES)"))
        self.assertNotIn("full_max", out)
        self.assertNotIn("est=1", one(out, "TL_DOOM"))
        self.assertIn("full_min=不可算(缺RULES)", one(out, "TL_HIT"))
        # No vanilla fallback for the knowledge gains either.
        self.assertIn("|know=81(收藏家)|me=不可算(缺RULES)|cap1=不可算(缺RULES)|", lines(out, "TL_CHOSEN")[0])

    def test_missing_rule_fields(self):
        def run(key, **kw):
            return self.run_tl(export(rules=without_rule(key), **kw), facility="85564")
        out = run("fac_destroy_h")   # only TL_HIT needs it
        self.assertIn("|full_min=33天(", one(out, "TL_DOOM"))
        self.assertEqual(one(out, "TL_HIT"), "TL_HIT|id=85564|reg=东欧|rm=2|full_min=不可算(缺RULES)")
        for key in ("fortress_doom_add", "fac_max", "de_doom", "fac_doom_h", "fac_build_d", "fac_start_doom",
                    "month_h", "sabotage_doom"):
            with self.subTest(key=key):
                self.assertIn("|full_min=不可算(缺RULES)", one(run(key), "TL_DOOM"))
        # de_fac_cut_d is needed only when a New Construction or secret dark event is pending.
        self.assertIn("|full_min=33天(", one(run("de_fac_cut_d"), "TL_DOOM"))
        secret = ["DARK_EVENT|de_id=2|list=pending|de=???|secret=1|cost=20 情报"]
        self.assertIn("|full_min=不可算(缺RULES)", one(run("de_fac_cut_d", dark=secret), "TL_DOOM"))
        # doom_accel only while accelerating.
        accel = "AVATAR|doom=5/12|accelerating=1"
        self.assertIn("|full_min=不可算(缺RULES)", one(run("doom_accel", avatar=accel), "TL_DOOM"))
        self.assertIn("|full_min=", one(run("doom_accel"), "TL_DOOM"))
        # month_h and sabotage_doom only with the Sabotage order; doom_grace_h only in the lose countdown.
        no_card = [l.replace("ResCard_Sabotage", "ResCard_Other") for l in export(rules=without_rule("month_h"))]
        doom = one(self.run_tl(no_card), "TL_DOOM")
        self.assertNotIn("sabotage=1", doom)
        self.assertNotIn("不可算(缺RULES)", doom)
        self.assertIn("|full_min=33天(", one(run("doom_grace_h"), "TL_DOOM"))
        self.assertEqual(lines(run("hunt_steps"), "TL_CHOSEN")[0].count("|hunt=3/不可算(缺RULES)|"), 1)
        ch = lines(run("kn_capture"), "TL_CHOSEN")[0]
        self.assertIn("|me=85|cap1=不可算(缺RULES)|", ch)
        self.assertIn("|me=不可算(缺RULES)|cap1=不可算(缺RULES)", lines(run("kn_levels"), "TL_CHOSEN")[0])

    def test_lose_timer(self):
        out = self.run_tl(export(avatar="AVATAR|doom=12/12|lose_timer=10d5h0m"), facility="85564")
        doom = one(out, "TL_DOOM")
        self.assertIn("|lose_timer=10d5h0m", doom)
        self.assertNotIn("full_min", doom)
        # Destroying takes the meter to 10/12, which ends the countdown (stops_timer=1); the paused timers resume
        # 672 h plus the 72 h grace period later (their time left is unknown, at least 0): 9 at 283 (Sabotage),
        # 11 at 744 (facility), 12 at 744 (fortress).
        self.assertEqual(one(out, "TL_HIT"), "TL_HIT|id=85564|reg=东欧|rm=2|stops_timer=1|resume_h=744(推迟672+宽限72)"
                                             "|full_min=31天(10+设施≤2+要塞≤1-破坏1)|est=1")
        out = self.run_tl(export(avatar="AVATAR|doom=12/12|lose_timer=10d5h0m", rules=without_rule("doom_grace_h")),
                          facility="85564")
        self.assertEqual(one(out, "TL_HIT"), "TL_HIT|id=85564|reg=东欧|rm=2|stops_timer=1|full_min=不可算(缺RULES)|est=1")
        # A facility holding no doom leaves the meter full: the countdown runs on, nothing more to compute.
        body = [l for l in export(avatar="AVATAR|doom=12/12|lose_timer=10d5h0m") if "mission_id=85564" not in l]
        self.assertEqual(one(self.run_tl(body, facility="85564"), "TL_HIT"),
                         "TL_HIT|id=85564|reg=东欧|rm=0|stops_timer=0|est=1")
        self.assertNotIn("full_min", one(self.run_tl(export(avatar="AVATAR|doom=12/12|lose_timer=10d5h0m")),
                                         "TL_DOOM"))

    def test_accelerating_halves_intervals(self):
        base = "AVATAR|doom=8/12|accelerating=1"
        out = self.run_tl(export(avatar=base))
        doom = one(out, "TL_DOOM")
        self.assertIn("|accel=1|", doom)
        # No build timer shown and 2 facilities < 5: a build may come now. 8 -> 13 at 0 = full now.
        self.assertIn("|full_min=0天(8+设施≤2+要塞≤1+新设施≤2)|", doom)
        slow = fields(one(self.run_tl(export(avatar="AVATAR|doom=1/12|new_facility_weeks=9")), "TL_DOOM"))
        fast = fields(one(self.run_tl(export(avatar="AVATAR|doom=1/12|new_facility_weeks=9|accelerating=1")),
                          "TL_DOOM"))
        self.assertLess(int(fast["full_min"].split("天")[0]), int(slow["full_min"].split("天")[0]))
        # Playing the facility mission stops the acceleration (ProcessMissionResults) before the delay, so
        # TL_HIT uses the normal intervals: 6 at 0, 5 at 283 (Sabotage), 10 at 672 (facility, fortress,
        # build), 9 at 787, 10 at 1008, 9 at 1291, 11 at 1320 (build), 12 at 1344 = 56 days.
        out = self.run_tl(export(avatar=base), facility="85564")
        self.assertEqual(one(out, "TL_HIT"), "TL_HIT|id=85564|reg=东欧|rm=2|full_min=56天(6+设施≤2+要塞≤3+新设施≤4-破坏3)"
                                             "|est=1")

    def test_pending_dark_events(self):
        de = ["DARK_EVENT|de_id=1|list=pending|de=小型突破|de_t=DarkEvent_MinorBreakthrough",
              "DARK_EVENT|de_id=2|list=pending|de=???|secret=1|cost=20 情报",
              "DARK_EVENT|de_id=3|list=active|de=大型突破|de_t=DarkEvent_MajorBreakthrough",
              "DARK_EVENT|de_id=4|list=pending|de=新建设|de_t=DarkEvent_NewConstruction"]
        out = self.run_tl(export(avatar="AVATAR|doom=5/12|new_facility_weeks=1", dark=de))
        f = fields(one(out, "TL_DOOM"))
        # Minor +1 and the secret event counted as the largest breakthrough (+2), both now, plus the facility
        # and fortress ticks: 5 -> 11 at 0; New Construction moves the new facility from 144 h to now -> 13.
        self.assertEqual(f["de_doom"], "小型突破,秘密,新建设")
        self.assertEqual(f["full_min"], "0天(5+突破1+秘密≤2+设施≤2+要塞≤1+新设施≤2)")
        out = self.run_tl(export(avatar="AVATAR|doom=5/12|new_facility_weeks=1", dark=de[:3]))
        self.assertEqual(fields(one(out, "TL_DOOM"))["full_min"], "6天(5+突破1+秘密≤2+设施≤2+要塞≤1+新设施≤2)")   # 11 at 0, 13 at 144 h

    def test_without_soldiers_section(self):
        body = [l for l in export() if not l.startswith(("SECTION|name=soldiers", "SOLDIER|"))]
        body[-1] = f"END|seq=1|lines={len(body)}"
        out = self.run_tl(body)
        self.assertNotIn("deploy=", out)
        self.assertNotIn("back=", out)

    def test_no_month_end_without_network(self):
        out = self.run_tl(export(network=False))
        self.assertFalse([l for l in lines(out, "TL_EV") if "kind=月末" in l])
        self.assertIn("TL_EV|h=101|kind=隐秘行动", out)

    def test_missing_records(self):
        body = [f"BEGIN|v={V}|seq=2|trigger=t|date=2035-03-01T07:00|history=1|realtime=1|load=1|load_kind=save"
                "|rewind=0|campaign_changed=0|screen=UIFacilityGrid", "END|seq=2|lines=2"]
        out = self.run_tl(body, facility="1")
        self.assertTrue(out.startswith("# timeline v=3"))
        self.assertFalse([l for l in out.splitlines() if l.startswith("TL_")])

    def test_short_keys(self):
        """Every key the report writes is a shared short key (xse_report.SHORT_KEYS)."""
        lose = "AVATAR|doom=12/12|lose_timer=10d5h0m|accelerating=1|meter_hidden=1"
        de = ["DARK_EVENT|de_id=1|list=pending|de=小型突破|de_t=DarkEvent_MinorBreakthrough"]
        bodies = [export(dark=de), export(avatar=lose), export(rules=None),
                  export(chosen=(CHOSEN_360, CHOSEN_361 + "|defeated=1")),
                  export(chosen=(CHOSEN_360 + "|kn_scalar=0.67", CHOSEN_361)),
                  [l for l in export(avatar=lose) if "mission_id=85564" not in l]]
        bodies += [scan_export(at=at, market="open") for at in ("supply_drop", "region", "faction_hq")]
        for body in bodies:
            for vis in ("player", "all"):
                text = self.run_tl(body, visibility=vis, facility="85564")
                keys = {p.split("=", 1)[0] for line in text.splitlines() if not line.startswith("#")
                        for p in line.split("|")[1:]}
                self.assertLessEqual(keys, set(xr.SHORT_KEYS), (vis, keys - set(xr.SHORT_KEYS)))

    def test_bad_visibility(self):
        with self.assertRaises(xq.XseError):
            self.run_tl(export(), visibility="spoiler")

    @unittest.skipUnless(os.environ.get("XSE_TIMELINE_LOGS"), "set XSE_TIMELINE_LOGS to real logs")
    def test_cap_on_real_logs(self):
        for path in os.environ["XSE_TIMELINE_LOGS"].split(os.pathsep):
            for vis in ("player", "all"):
                with self.subTest(path=path, visibility=vis):
                    self.assertLessEqual(len(tl.timeline_text(log_path=path, visibility=vis)), CAP)


if __name__ == "__main__":
    unittest.main()
