#!/usr/bin/env python3
"""Build synthetic WOTCStrategyExport logs (Launch.log text) for testing the query tools before playing.

Requires Python 3.9+ and uses only the standard library.

The builder is driven by XseExportSpec.json:
  - BEGIN's v is the spec "version";
  - every required field a caller leaves out is filled from DEFAULTS, a per-record table of values
    taken from real exports; a required field with no default raises MockError naming the record
    and field, so a spec change makes the generator fail loudly instead of writing a wrong export;
  - a field that is not in the spec raises MockError;
  - SECTION counts and END lines are computed from the records.
Display names are escaped as FORMAT.md says; template names (*_t) are never escaped.

Usage:
  uv run python tools/xse_mock.py --list
  uv run python tools/xse_mock.py squad_select --out <file>
  uv run python tools/xse_mock.py all --out <folder>      # one <scenario>.log per scenario

Library use:
  ex = MockExport(date="2035-06-15T10:00", screen="UIFacilityGrid")
  s = ex.soldier("Ana Ruiz", "Ranger", 5)
  log = MockLog(); log.export(ex); log.write(path)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

SPEC_PATH = Path(__file__).with_name("XseExportSpec.json")


class MockError(Exception):
    """Raised when a record cannot be built: unknown record or field, or a required field without a value."""


def load_spec(path: Path = SPEC_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# --- escaping ----------------------------------------------------------------------------------

def escape(value) -> str:
    """Escape a display name as FORMAT.md 输出格式 says.

    Non-ASCII becomes \\uXXXX, '\\' becomes '\\\\', '|' and '=' become \\u007C and \\u003D,
    newline becomes \\n, CR is dropped, and other control characters and DEL become \\uXXXX.
    """
    out = []
    for ch in str(value):
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            continue
        elif ch in "|=" or o < 32 or o >= 127:
            if o > 0xFFFF:  # UnrealScript strings are UTF-16; write the surrogate pair.
                o -= 0x10000
                out.append(f"\\u{0xD800 + (o >> 10):04X}\\u{0xDC00 + (o & 0x3FF):04X}")
            else:
                out.append(f"\\u{o:04X}")
        else:
            out.append(ch)
    return "".join(out)


def _text(v) -> str:
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (list, tuple)):
        return ",".join(_text(x) for x in v)
    return str(v)


# --- defaults ----------------------------------------------------------------------------------

def _next_id(ctx, f):
    return ctx.new_id()


def _pos(rtype):
    """Default for a 1-based position field: one more than the records of rtype so far."""
    def f(ctx, fields):
        return 1 + sum(1 for r in ctx.records() if r.type == rtype)
    return f


def _days(ctx, f):
    h = int(f.get("hours", 0) or 0)
    return -(-h // 24) if h > 0 else None


def _time(ctx, f):
    d = f.get("days")
    return f"{d} 天" if d not in (None, "") else None


SCREEN_SHORT = {
    "UIFacilityGrid": "avenger", "UIStrategyMap": "geoscape", "UISquadSelect": "squad_select",
    "UIChooseResearch": "choose_research", "UIChooseProject": "choose_project",
    "UIResistanceReport": "resistance_report", "UIStrategyPolicy": "resistance_orders",
    "UICovertActions": "covert_actions", "UIArmory_PromotionHero": "promotion_hero",
    "UIArmory_PromotionPsiOp": "promotion_psi", "UIArmory_Promotion": "promotion",
    "UIBlackMarket_Buy": "black_market_buy", "UIBlackMarket_Sell": "black_market_sell",
    "UIOfficerTrainingSchool": "gts",
}


def screen_short(screen):
    if screen.startswith("UIMission"):
        return "mission_screen"
    return SCREEN_SHORT.get(screen, "avenger")


# Values for fields callers usually leave out, taken from real exports.
# A callable gets (context, fields so far) and returns the value, or None to leave the field out.
# Optional fields listed here are written too, unless the caller passes None.
DEFAULTS = {
    "BEGIN": {
        "v": lambda ctx, f: ctx.spec["version"], "seq": lambda ctx, f: ctx.seq,
        "trigger": lambda ctx, f: f"{screen_short(ctx.screen)}_{ctx.event_kind}",
        "screen": lambda ctx, f: ctx.screen, "date": lambda ctx, f: ctx.date,
        "history": lambda ctx, f: ctx.history, "realtime": lambda ctx, f: ctx.realtime,
        "load": 1, "load_kind": "save", "rewind": 0, "campaign_changed": 0,
        "selected_mission": lambda ctx, f: ctx.selected_mission,
    },
    "CAMPAIGN": {
        "campaign": "2026.11.30-20.15.42", "difficulty": "指挥官", "difficulty_n": 2,
        "tactical_difficulty_n": 2, "strategy_difficulty_n": 2, "game_length_n": 1, "ironman": 0,
        "tutorial": 0, "xpack_narrative": 1, "integrated_dlc": 1, "second_wave": "", "second_wave_t": "",
        "narrative_dlc_t": "",
        "required_dlc_t": "XCom_DLC_Day0,DLC_1,DLC_2,DLC_3,TLE,X2WOTCCommunityHighlander,WOTCStrategyExport",
    },
    "RESOURCES": {
        "supplies": 240, "monthly_supplies": 258, "intel": 95, "alloys": 56, "elerium": 53, "elerium_cores": 1,
        "ability_points": 40, "scientists": 6, "engineers": 7, "contacts": "5/7", "power": "40/51",
        "power_state": "ePowerState_Green", "modular_weapons": 1, "reuse_upgrades": 0, "reuse_pcs": 0,
        "can_cure_traits": 0,
    },
    "INV": {"qty": 1, "cat": "Utility", "tier": 0},
    "SOLDIER": {
        "id": _next_id, "nick": "", "rank": "中士", "rank_n": 3, "class": "游侠", "class_t": "Ranger",
        "char_t": "Soldier", "status": "可供使用", "status_n": "", "status_unit": "", "hq_status": "eStatus_Active",
        "can_deploy": 1, "mental": "准备", "mental_t": "eMentalState_Ready", "will": "45/45", "hp": "7/7",
        "aim": 75, "mob": 12, "def": 0, "dodge": 0, "hack": 10, "psi": 0, "armor": 0, "in_squad": 0,
        "util_slots": 2, "util_used": 1, "pcs_slots": 1, "comint": "标准", "comint_t": "eComInt_Standard", "ap": 6,
        "kills": 0,
    },
    "S_BOND": {"level": 1},
    "S_BOND_AVAIL": {"next_level": 1},
    "S_COHESION": {"level": 0, "cohesion": 10, "threshold": 30, "compat": "1.2000", "compat_label": "高 (6.0)"},
    "S_TRAIT": {"desc": ""},
    "S_TRAIT_PENDING": {"desc": ""},
    "S_PERK": {"ap_cost": 10, "can_buy": 0},
    "S_PERK_HIDDEN": {"ap_cost": 0, "can_buy": 0},
    "S_PERK_ROLLED": {"ap_cost": 11, "can_buy": 0},
    "S_PSI_TRAIN": {"hours": 112, "days": _days, "time": _time},
    "S_PSI_NEXT": {"hours": 120, "days": _days, "time": _time},
    "S_PSI_HIDDEN": {"hours": 168, "days": _days, "time": _time},
    "STAFF": {
        "id": _next_id, "type": "engineer",
        "char_t": lambda ctx, f: "Engineer" if f.get("type") == "engineer" else "Scientist",
        "skill": 5, "status": "available",
        "status_text": lambda ctx, f: "忙碌中" if f.get("status") == "busy" else "可以指派", "assignable": 1,
    },
    "MISSION": {
        "id": _next_id, "source": "游击行动", "source_t": "MissionSource_GuerillaOp", "mission": "摧毁外星人中继器",
        "mission_t": "DestroyRelay", "op": "巫术老鹰行动", "region": "", "region_t": "None", "difficulty": "困难",
        "reward": "", "can_launch": 1, "squad_max": 6,
    },
    "M_DARKEVENT": {"hidden": 0, "pre": ""},
    "M_ENEMIES": {
        "status": "not_cached", "count": 8, "types": "", "types_t": "", "unknown_types": 0, "shadow_count": 8,
        "shadow_crew": "", "cached_fl": 12, "cached_al": 3,
    },
    "RESEARCH": {"science": 50, "shadow_chamber": 1},
    "R_PROJECT": {"list": "labs", "paused": 0, "hours": 60, "days": _days, "time": _time, "pct": 30},
    "R_AVAIL": {
        "list": "labs", "hours": 96, "days": _days, "time": _time, "cost": "", "cost_t": "", "afford": 1,
        "can_start": 1, "meets_req": 1, "req": "", "paused": 0, "priority": 0, "tier": 1, "summary": "",
    },
    "PG": {"rate": 10, "discount_pct": 0},
    "PG_QUEUE": {"pos": _pos("PG_QUEUE"), "hours": 48, "days": _days, "time": _time},
    "PG_AVAIL": {
        "list": "proving_ground", "hours": 84, "days": _days, "time": _time, "cost": "", "cost_t": "", "afford": 1,
        "can_start": 1, "meets_req": 1, "req": "", "paused": 0, "priority": 0, "tier": 1, "summary": "",
    },
    "ENGINEERING": {"engineering": 45},
    "BUILD_QUEUE": {"hours": 48, "days": _days, "time": _time},
    "BUILD": {
        "tab": "misc", "cat": "Utility", "tier": 1, "owned": 0, "hours": 0, "instant": 1, "cost": "", "cost_t": "",
        "afford": 1, "can_build": 1, "req": "",
    },
    "AVENGER": {"construction_rate": 5, "power": "40/51"},
    "ROOM": {"room_id": _next_id, "map": _pos("ROOM"), "row": -1, "state": "core"},
    "R_STAFF": {"kind": "facility", "slot": 0, "type": "engineer"},
    "R_UPGRADE": {"status": "installed"},
    "FAC_BUILD": {
        "cost": "150 补给", "cost_t": "Supplies:150", "afford": 1, "power": -3, "has_power": 1, "can_build": 1,
        "req": "", "hours": 480, "days": _days, "time": _time, "summary": "",
    },
    "GTS_UNLOCK": {"summary": ""},
    "RES_NETWORK": {"contacts": "5/7", "contact_researched": 1, "outpost_researched": 1, "month_end_h": 386},
    "CONTINENT": {"continent_id": _next_id},
    "REGION": {"region_id": _next_id, "level": "unlocked", "linked": ""},
    "FACTION": {"faction_id": _next_id, "known": 1},
    "COVERT": {
        "action_id": _next_id, "status": "available", "objective": "", "hours": 192, "days": _days, "location": "",
        "cost": "", "cost_t": "", "afford": 1,
    },
    "CA_STAFF": {"type": "soldier", "slot_t": "CovertActionSoldierStaffSlot"},
    "CA_COST": {"afford": 1},
    "AVATAR": {"doom": "4/12"},
    "DOOM_SOURCE": {"region": "", "doom": 1},
    "DARK_EVENT": {"de_id": _next_id, "list": "pending"},
    "CHOSEN": {"chosen_id": _next_id, "known": 1},
    "CHOSEN_TRAIT": {"kind": "strength"},
    "RULER": {"seen": 1},
    "RULES": {
        "kn_month": 4, "kn_capture": 20, "kn_extract": 10, "kn_retaliation": 15, "kn_levels": "24,49,74,99,100",
        "fac_doom_h": "950-1050", "fortress_doom_h": "336-336", "fac_doom_add": "1:75,2:25", "doom_accel": "0.5",
        "fac_build_first_d": "40-44", "fac_build_d": "27-29", "lose_h": "272-368", "chosen_gap": 3,
        "fortress_doom_add": "1:100", "fac_destroy_h": 672, "fac_max": 5,
        "de_doom": "DarkEvent_MinorBreakthrough:1,DarkEvent_MajorBreakthrough:2", "de_fac_cut_d": 14,
        "fac_start_doom": "1:75,2:25", "doom_grace_h": 72, "month_h": "504-504", "sabotage_doom": 1, "hunt_steps": 3,
        "rank_names": "新兵,二等兵,下士,中士,中尉,上尉,少校,上校",
    },
    "EVENT": {"pos": _pos("EVENT"), "kind": "other", "hours": 24,
              "days": lambda ctx, f: -(-int(f["hours"]) // 24) if int(f.get("hours", 0)) >= 0 else None},
    "RECRUIT": {
        "id": _next_id, "country": "美国", "country_t": "Country_USA", "cost": "25 补给", "cost_t": "Supplies:25",
        "afford": 1, "will": 40, "hp": 5, "aim": 65, "mob": 12, "def": 0, "dodge": 0, "hack": 5, "psi": 0,
        "comint": "标准", "comint_t": "eComInt_Standard",
    },
    "SCAN_SITE": {"site_id": _next_id, "kind": "poi"},
    "BLACK_MARKET": {"state": "hidden"},
    "BM_BUY": {"pos": _pos("BM_BUY"), "kind": "item", "reward_t": "Reward_Item", "afford": 1, "desc": ""},
    "BM_BUY_HIDDEN": {"pos": _pos("BM_BUY_HIDDEN"), "kind": "item", "reward_t": "Reward_Item", "afford": 1,
                      "desc": ""},
    "BM_SELL": {"qty": 1},
    "BM_SELL_HIDDEN": {"qty": 1},
    "PJ": {"visible": 1, "cost_t": "", "meets_req": 1},
    "PJ_ALT": {"meets": 0},
    "PJ_REPEAT": {"visible": 1, "meets_req": 1},
    "SKIP": {"trigger": "avenger_focus", "reason": "unchanged", "load": 1, "history": 100, "screen": ""},
    "PHASE": {"phase": "tactical", "seq": lambda ctx, f: ctx.next_seq(),
              "campaign": lambda ctx, f: ctx.campaign, "date": lambda ctx, f: ctx.date},
}

# Records that no section counts and that have no ref to a counted record: the section they go in.
# Records with a ref, such as S_ITEM.id -> SOLDIER.id, go in the target's section without being listed.
SECTION_OF = {
    "RESEARCH": "research", "R_PROJECT": "research", "PG": "proving_ground", "ENGINEERING": "build_items",
    "BUILD_QUEUE": "build_items", "AVENGER": "facilities", "FAC_BUILD": "facilities",
    "RES_NETWORK": "resistance", "R_HAND": "resistance", "AVATAR": "threats", "BLACK_MARKET": "black_market",
    "BM_BUY_HIDDEN": "black_market", "BM_SELL_HIDDEN": "black_market",
}
HEAD = ("BEGIN", "CAMPAIGN", "ENCTEST")
COMPUTED = ("SECTION", "END")


class Rec:
    """One record: its type, unescaped field values in spec order, and its section."""

    def __init__(self, rtype, fields, section=None):
        self.type, self.fields, self.section = rtype, fields, section
        self.parent = None

    def __getitem__(self, key):
        return self.fields[key]

    def get(self, key, default=None):
        return self.fields.get(key, default)

    def __repr__(self):
        return f"Rec({self.type}, {self.fields})"


class _Spec:
    def __init__(self, spec):
        self.raw = spec
        self.records = spec["records"]
        self.counted = {t: sec for sec, types in spec["sections"].items() for t in types}
        self.section_of = dict(self.counted)
        for ref in spec["refs"]:
            src = ref["from"].split(".")[0]
            for target in ref["to"]:
                dst = target.split(".")[0]
                if src not in self.section_of and dst in self.counted:
                    self.section_of[src] = self.counted[dst]
        for t, sec in SECTION_OF.items():
            self.section_of.setdefault(t, sec)

    def rdef(self, rtype):
        d = self.records.get(rtype)
        if d is None:
            raise MockError(f"{rtype}: 不是 spec 里的记录类型")
        return d

    def build(self, rtype, given, ctx):
        """Return the field dict for rtype in spec order, filling defaults; raise MockError on spec mismatches."""
        d = self.rdef(rtype)
        defaults = DEFAULTS.get(rtype, {})
        required, optional = list(d.get("required", [])), list(d.get("optional", []))
        var = d.get("variants")
        if var:
            sel = var["field"]
            val = given[sel] if sel in given else defaults.get(sel)
            if callable(val):
                val = val(ctx, dict(given))
            case = var["cases"].get("" if val is None else _text(val))
            if case is None:
                raise MockError(f"{rtype}: {sel}={val} 不是 spec 里的取值")
            required += case.get("required", [])
            optional += case.get("optional", [])
        order = list(dict.fromkeys(required + optional))
        allowed = set(order)
        for k in given:
            if k not in allowed:
                raise MockError(f"{rtype}: 字段 '{k}' 不在 spec 里")
        values = {}
        for k in order:  # static values first, so callables can read them
            v = given[k] if k in given else defaults.get(k)
            if v is not None and not callable(v):
                values[k] = v
        for k in order:
            v = None if k in given else defaults.get(k)
            if callable(v):
                v = v(ctx, values)
                if v is not None:
                    values[k] = v
        out = {}
        for k in order:
            if values.get(k) is None:
                if k in required:
                    raise MockError(f"{rtype}.{k}: spec 要求必填，调用方没给，默认值表 DEFAULTS 里也没有")
                continue
            out[k] = _text(values[k])
        return out

    def render(self, rtype, fields):
        raw = set(self.records.get(rtype, {}).get("raw", []))
        parts = [rtype]
        for k, v in fields.items():
            if k in raw:
                parts.append(f"{k}={v}")
            elif k.endswith("_t"):
                if not v.isascii() or any(c in v for c in "|=\n\r\\"):
                    raise MockError(f"{rtype}.{k}: 模板名只能是 ASCII，且不含 | = \\ 和换行: {v!r}")
                parts.append(f"{k}={v}")
            else:
                parts.append(f"{k}={escape(v)}")
        return "|".join(parts)


# --- game tables (display names as in the Chinese client; people's names are invented) ------

RANKS = ["新兵", "列兵", "下士", "中士", "中尉", "上尉", "少校", "上校"]

# class_t: name, char_t, primary (item_t, item, upg_slots), secondary (item_t, item), util_slots, flags, abilities
CLASSES = {
    "Ranger": ("游侠", "Soldier", ("Shotgun_MG", "碎片枪", 2), ("Sword_MG", "电弧剑"), 1, {},
               [("幽灵", "Phantom"), ("剑击", "SwordSlice")]),
    "Sharpshooter": ("神枪手", "Soldier", ("SniperRifle_MG", "磁力狙击步枪", 2), ("Pistol_MG", "磁力手枪"), 2, {},
                     [("小队视野", "Squadsight"), ("手枪射击", "PistolStandardShot")]),
    "Grenadier": ("榴弹兵", "Soldier", ("Cannon_MG", "磁力加农炮", 2), ("GrenadeLauncher_MG", "高级榴弹发射器"), 1,
                  {"grenade_slot": 1}, [("发射榴弹", "LaunchGrenade"), ("压制", "Suppression")]),
    "Specialist": ("专家", "Soldier", ("AssaultRifle_MG", "磁力步枪", 2), ("Gremlin_MG", "小精灵 Mk II"), 2, {},
                   [("医疗协议", "MedicalProtocol"), ("侵入协议", "IntrusionProtocol")]),
    "PsiOperative": ("灵能兵", "Soldier", ("AssaultRifle_MG", "磁力步枪", 2), ("PsiAmp_CV", "灵能增幅器"), 2, {},
                     [("灵魂之火", "Soulfire")]),
    "Reaper": ("死神", "ReaperSoldier", ("VektorRifle_MG", "维克托步枪 Mk II", 2), ("Reaper_Claymore", "阔剑雷"), 1,
               {}, [("隐匿", "Shadow"), ("阔剑雷", "ThrowClaymore")]),
    "Skirmisher": ("散兵", "SkirmisherSoldier", ("Bullpup_MG", "无托步枪 Mk II", 2), ("WristBlade_MG", "腕刃 Mk II"),
                   1, {}, [("钩爪", "SkirmisherGrapple"), ("正义", "Justice")]),
    "Templar": ("圣殿骑士", "TemplarSoldier", ("ShardGauntlet_MG", "灵能拳套 Mk II", 0),
                ("Sidearm_MG", "自动手枪 Mk II"), 1, {}, [("刃击", "Rend"), ("偏斜", "Deflect")]),
    "Spark": ("SPARK", "SparkSoldier", ("SparkRifle_MG", "磁力重炮", 2), ("SparkBit_MG", "BIT Mk II"), 0,
              {"heavy_slot": 1}, [("突击", "Overdrive")]),
    "Rookie": ("新兵", "Soldier", ("AssaultRifle_CV", "突击步枪", 1), None, 1, {}, []),
}
ARMORS = {"Spark": ("PlatedSparkArmor", "加固骨架"), "Reaper": ("PlatedReaperArmor", "死神镀层护甲"),
          "Skirmisher": ("PlatedSkirmisherArmor", "散兵镀层护甲"), "Templar": ("PlatedTemplarArmor", "圣殿骑士镀层护甲"),
          "Rookie": ("KevlarArmor", "凯芙拉护甲")}
DEFAULT_ARMOR = ("MediumPlatedArmor", "掠食者护甲")
NO_WILL = {"Spark"}  # no comint or ap

STATES = {
    "ready": dict(status="可供使用", status_n="", status_unit="", hq_status="eStatus_Active", mental="准备",
                  mental_t="eMentalState_Ready", can_deploy=1),
    "on_mission": dict(status="任务中", status_n="", status_unit="", hq_status="eStatus_Active", mental="准备",
                       mental_t="eMentalState_Ready", can_deploy=1),
    "tired": dict(status="疲惫", status_n=7, status_unit="天", hq_status="eStatus_Active", mental="疲惫",
                  mental_t="eMentalState_Tired", can_deploy=1, will_rec_h=168),
    "shaken": dict(status="动摇", status_n=15, status_unit="天", hq_status="eStatus_Active", mental="动摇",
                   mental_t="eMentalState_Shaken", can_deploy=0, will_rec_h=360),
    "injured": dict(status="重伤", status_n=9, status_unit="天", hq_status="eStatus_Healing", mental="准备",
                    mental_t="eMentalState_Ready", can_deploy=0),
    "spark_repair": dict(status="轻伤", status_n=5, status_unit="天", hq_status="eStatus_Healing", mental="准备",
                         mental_t="eMentalState_Ready", can_deploy=1),
    "covert": dict(status="执行隐秘行动中", status_n=5, status_unit="天", hq_status="eStatus_CovertAction",
                   mental="准备", mental_t="eMentalState_Ready", can_deploy=0),
    "psi_training": dict(status="灵能训练中", status_n=5, status_unit="天", hq_status="eStatus_PsiTraining",
                         mental="准备", mental_t="eMentalState_Ready", can_deploy=1),
    "captured": dict(status="可供使用", status_n="", status_unit="", hq_status="eStatus_Active", mental="准备",
                     mental_t="eMentalState_Ready", can_deploy=None, captured=1),
}

CONTINENTS = [
    (36, "北美洲", "Continent_NorthAmerica", ("战时网络", "ResCard_ResistanceNetwork", "与新地区的联系立即建立。")),
    (37, "南美洲", "Continent_SouthAmerica", ("实弹训练", "ResCard_LiveFireTraining", "所有在游击战术学校训练的新兵都可取得中士的军衔。")),
    (38, "欧洲", "Continent_Europe", ("精神防线", "ResCard_MentalFortitude", "士兵恢复意志的速度加快。")),
    (39, "亚洲", "Continent_Asia", ("战术分析", "ResCard_TacticalAnalysis", "敌人在被发现后的第一回合行动点减少。")),
    (40, "非洲", "Continent_Africa", ("内部知识", "ResCard_InsideKnowledge", "隐秘行动风险降低。")),
    (41, "大洋洲", "Continent_Oceania", ("爆破小队", "ResCard_BombSquad", "榴弹兵的手雷伤害 +1。")),
]
# region_t: id, name, continent_id, linked ids, contact intel cost, monthly supply
REGIONS = {
    "WorldRegion_EastNA": (4, "美国东部", 36, (6, 14), 90, 75), "WorldRegion_WestNA": (6, "美国西部", 36, (4, 8, 28), 60, 70),
    "WorldRegion_SouthNA": (8, "新墨西哥", 36, (6, 10), 90, 80), "WorldRegion_NorthSA": (10, "新巴西", 37, (8, 12), 120, 60),
    "WorldRegion_SouthSA": (12, "新智利", 37, (10, 22, 34), 150, 55), "WorldRegion_WestEU": (14, "西欧", 38, (4, 16, 18), 120, 70),
    "WorldRegion_EastEU": (16, "东欧", 38, (14, 20), 150, 65), "WorldRegion_NorthAF": (18, "西非", 40, (14, 20, 22), 120, 60),
    "WorldRegion_EastAF": (20, "东非", 40, (16, 18, 22, 30), 60, 65), "WorldRegion_SouthAF": (22, "南非", 40, (12, 18, 20), 90, 60),
    "WorldRegion_EastAS": (24, "东亚", 39, (28, 32), 60, 81), "WorldRegion_WestAS": (26, "西亚", 39, (28, 30), 30, 90),
    "WorldRegion_NorthAS": (28, "新北极地区", 39, (6, 24, 26), 30, 70), "WorldRegion_SouthAS": (30, "新印度", 39, (20, 32, 26), 30, 85),
    "WorldRegion_NorthOC": (32, "新印度尼西亚", 41, (24, 30, 34), 30, 55), "WorldRegion_SouthOC": (34, "新澳大利亚", 41, (12, 32), 90, 60),
}
# faction_t: faction_id, name, faction_name (invented), hero class_t
FACTIONS = {"Faction_Reapers": (356, "死神", "暗夜守望", "Reaper"),
            "Faction_Skirmishers": (357, "散兵", "铁拳同盟", "Skirmisher"),
            "Faction_Templars": (358, "圣殿骑士", "星辉圣堂", "Templar")}
# chosen_t: chosen_id, name (invented), nickname, class, rival faction
CHOSEN = {"Chosen_Assassin": (360, "Ves-Tar Kolvin", "暗影之刃", "刺客", "Faction_Reapers"),
          "Chosen_Warlock": (361, "Zan-Kel Oruth", "灵魂收割者", "术士", "Faction_Skirmishers"),
          "Chosen_Hunter": (362, "Dor-Ak Myrran", "冷血追猎者", "猎人", "Faction_Templars")}
SOURCES = {"MissionSource_GuerillaOp": "游击行动", "MissionSource_Retaliation": "报复行动",
           "MissionSource_AlienNetwork": "外星设施", "MissionSource_Council": "议会任务",
           "MissionSource_SupplyRaid": "补给突袭", "MissionSource_ChosenStronghold": "天选者要塞",
           "MissionSource_Final": "外星人要塞", "MissionSource_Forge": "黑地数据坐标",
           "MissionSource_LandedUFO": "着陆的UFO", "MissionSource_ResistanceOp": "反抗军行动"}
RISK_LEVELS = ["低", "中等", "高"]
RISKS = {"CovertActionRisk_SoldierWounded": "士兵受伤", "CovertActionRisk_SoldierCaptured": "士兵被俘",
         "CovertActionRisk_Ambush": "伏击"}


class MockExport:
    """One export block. Add records with add() or the helpers; bodies() returns the XSE line bodies."""

    def __init__(self, date="2035-06-15T10:00", screen="UIFacilityGrid", seq=None, selected_mission=None,
                 event="open", history=None, realtime=None, spec=None, **begin):
        self.spec = spec if spec is not None else load_spec()
        self._spec = _Spec(self.spec)
        self.date, self.screen, self.seq, self.event_kind = date, screen, seq, event
        self.selected_mission = selected_mission
        self.history, self.realtime = history, realtime
        self.begin_fields = begin
        self.campaign_fields = {}
        self.sections = {name: [] for name in self.spec["sections"]}
        self.status = {}
        self.omitted = set()
        self._id = 1000

    # --- plumbing ------------------------------------------------------------------------------
    def new_id(self):
        self._id += 1
        return self._id

    def records(self):
        return [r for recs in self.sections.values() for r in recs]

    def campaign(self, **fields):
        """Override CAMPAIGN fields; pass status="missing" for the missing-settings form."""
        self.campaign_fields.update(fields)

    def set_status(self, section, status):
        """Set SECTION status, such as no_facility for proving_ground or gts."""
        if section not in self.sections:
            raise MockError(f"没有段 '{section}'")
        self.status[section] = status

    def omit(self, *sections):
        """Leave whole sections out of the export, as a partial export would."""
        for s in sections:
            if s not in self.sections:
                raise MockError(f"没有段 '{s}'")
            self.omitted.add(s)

    def add(self, rtype, parent=None, **fields) -> Rec:
        """Add one record and return it.

        parent: the main record this one belongs to, such as a SOLDIER for S_ITEM. The record is placed
        after the parent's other sub-records, and its ref field (S_ITEM.id) is filled from the parent.
        A Rec passed as a field value stands for its id.
        """
        if rtype in HEAD or rtype in COMPUTED:
            raise MockError(f"{rtype} 由生成器自己写，不能 add")
        d = self._spec.rdef(rtype)
        if d.get("scope") != "block":
            raise MockError(f"{rtype} 在导出块外，用 MockLog 写")
        section = self._spec.section_of.get(rtype)
        if section is None:
            raise MockError(f"{rtype}: 不知道属于哪一段，请在 xse_mock.SECTION_OF 里补上")
        fields = {k: (v["id"] if isinstance(v, Rec) and "id" in v.fields else v) for k, v in fields.items()}
        if parent is not None:
            mine, theirs = self._parent_field(rtype, parent)
            fields.setdefault(mine, parent[theirs])
        rec = Rec(rtype, self._spec.build(rtype, fields, self), section)
        recs = self.sections[section]
        if parent is None:
            recs.append(rec)
        else:
            if parent.section != section:
                raise MockError(f"{rtype} 和父记录 {parent.type} 不在同一段")
            i = recs.index(parent) + 1
            while i < len(recs) and recs[i].parent is parent:
                i += 1
            rec.parent = parent
            recs.insert(i, rec)
        return rec

    def _parent_field(self, rtype, parent):
        found = []
        for ref in self.spec["refs"]:
            src, src_f = ref["from"].split(".")
            if src != rtype or ref.get("list"):
                continue
            for t in ref["to"]:
                dst, dst_f = t.split(".")
                if dst == parent.type:
                    found.append((not ref.get("parent", False), src_f, dst_f))
        if not found:
            raise MockError(f"spec 的 refs 里没有 {rtype} 指向 {parent.type} 的引用")
        found.sort()
        return found[0][1], found[0][2]

    # --- output --------------------------------------------------------------------------------
    def bodies(self, seq=None):
        """Return the export's XSE line bodies (after "XSE: XSE|"), BEGIN to END."""
        if seq is not None:
            self.seq = seq
        if self.seq is None:
            self.seq = 1
        if self.history is None:
            self.history = 140000 + int(self.seq) * 7
        if self.realtime is None:
            self.realtime = 100 + int(self.seq) * 10
        if isinstance(self.selected_mission, Rec):
            self.selected_mission = self.selected_mission["id"]
        sp = self._spec
        lines = [sp.render("BEGIN", sp.build("BEGIN", dict(self.begin_fields), self))]
        lines.append(sp.render("CAMPAIGN", sp.build("CAMPAIGN", dict(self.campaign_fields), self)))
        first = next((r for r in self.sections["soldiers"] if r.type == "SOLDIER"), None)
        cls = first.get("class", "") if first is not None else ""
        lines.append(sp.render("ENCTEST", sp.build("ENCTEST", {"raw": cls, "esc": cls}, self)))
        for name, recs in self.sections.items():
            if name in self.omitted:
                continue
            counted = set(self.spec["sections"][name])
            sec = {"name": name, "count": sum(1 for r in recs if r.type in counted)}
            if name in self.status:
                sec["status"] = self.status[name]
            lines.append(sp.render("SECTION", sp.build("SECTION", sec, self)))
            lines += [sp.render(r.type, r.fields) for r in recs]
        lines.append(sp.render("END", sp.build("END", {"seq": self.seq, "lines": len(lines) + 1}, self)))
        return lines

    # --- helpers: soldiers -----------------------------------------------------------------------
    def soldier(self, name, class_t="Ranger", rank_n=3, *, state="ready", nick="", in_squad=0, will=None, hp=None,
                abilities=(), primary=None, upgrades=(), armor=None, utils=(("Medikit", "医疗包"),), pcs=(),
                traits=(), pending_traits=(), perks=(), rolled_perks=(), hidden_perks=(), **fields) -> Rec:
        """Add a SOLDIER with its S_ABIL and S_ITEM records, and optional traits and perks.

        state: a key of STATES (ready, on_mission, tired, shaken, injured, spark_repair, covert, psi_training,
        captured); tired and shaken soldiers get will_rec_h. traits: (trait, trait_t, desc[, perfect_missions]);
        pending_traits: (trait, trait_t, desc). perks / rolled_perks / hidden_perks: dicts of S_PERK fields.
        upgrades and pcs: (name, template). utils: (template, name). primary / armor override the class gear.
        """
        if class_t not in CLASSES:
            raise MockError(f"CLASSES 里没有兵种 {class_t}")
        cname, char_t, prim, sec, util_slots, flags, base_abil = CLASSES[class_t]
        hp_max = 10 if class_t == "Spark" else 4 + rank_n
        if hp is None:
            hp = f"{hp_max - (3 if state in ('injured', 'spark_repair') else 0)}/{hp_max}"
        if will is None:
            will = {"tired": "28/48", "shaken": "12/50"}.get(state, f"{44 + rank_n}/{44 + rank_n}")
        f = dict(name=name, nick=nick, rank=RANKS[min(rank_n, 7)], rank_n=rank_n, class_t=class_t, char_t=char_t,
                 will=will, hp=hp, aim=65 + 3 * rank_n, in_squad=in_squad, util_slots=util_slots,
                 util_used=len(utils), pcs_slots=1 if rank_n > 0 and class_t != "Spark" else 0, ap=3 * rank_n)
        f["class"] = cname
        if class_t in NO_WILL:
            f.update(comint=None, comint_t=None, ap=None, util_used=0)
        f.update(flags)
        f.update(STATES[state])
        f.update(fields)
        s = self.add("SOLDIER", **f)
        for abil, abil_t in list(base_abil) + list(abilities):
            self.add("S_ABIL", s, abil=abil, abil_t=abil_t)
        a_t, a_name = armor or ARMORS.get(class_t, DEFAULT_ARMOR)
        self.add("S_ITEM", s, slot="eInvSlot_Armor", item=a_name, item_t=a_t)
        p_t, p_name, slots = primary or prim
        pf = {}
        if slots:
            pf = dict(upg_slots=slots, upg_used=len(upgrades))
            if upgrades:
                pf.update(upgrades=",".join(u[0] for u in upgrades), upgrades_t=",".join(u[1] for u in upgrades))
        self.add("S_ITEM", s, slot="eInvSlot_PrimaryWeapon", item=p_name, item_t=p_t, **pf)
        if sec:
            self.add("S_ITEM", s, slot="eInvSlot_SecondaryWeapon", item=sec[1], item_t=sec[0])
        if class_t != "Spark":
            self.add("S_ITEM", s, slot="eInvSlot_Utility", item="XPad", item_t="XPad")
            for u_t, u_name in utils:
                self.add("S_ITEM", s, slot="eInvSlot_Utility", item=u_name, item_t=u_t)
        for p_name, p_t in pcs:
            self.add("S_ITEM", s, slot="eInvSlot_CombatSim", item=p_name, item_t=p_t)
        for t in traits:
            self.add("S_TRAIT", s, trait=t[0], trait_t=t[1], desc=t[2], perfect_missions=t[3] if len(t) > 3 else 0)
        for t in pending_traits:
            self.add("S_TRAIT_PENDING", s, trait=t[0], trait_t=t[1], desc=t[2])
        for kind, rows in (("S_PERK", perks), ("S_PERK_ROLLED", rolled_perks), ("S_PERK_HIDDEN", hidden_perks)):
            for p in rows:
                self.add(kind, s, **p)
        return s

    def cohesion(self, a, b, **fields) -> Rec:
        """Add S_COHESION for a pair, filed under the soldier with the smaller id."""
        lo, hi = sorted((a, b), key=lambda s: int(s["id"]))
        return self.add("S_COHESION", lo, mate_id=hi["id"], mate=hi["name"], **fields)

    def bond(self, a, b, level=1, **cohesion) -> None:
        """Add S_BOND on both soldiers and their S_COHESION."""
        for x, y in ((a, b), (b, a)):
            self.add("S_BOND", x, mate_id=y["id"], mate=y["name"], level=level)
        cohesion.setdefault("cohesion", {1: 80, 2: 180, 3: 300}.get(level, 80))
        if level < 3:
            cohesion.setdefault("threshold", {1: 180, 2: 300}[level])
        self.cohesion(a, b, level=level, **cohesion)

    def bond_avail(self, a, b, next_level=1) -> Rec:
        return self.add("S_BOND_AVAIL", a, mate_id=b["id"], mate=b["name"], next_level=next_level)

    # --- helpers: staff and Avenger --------------------------------------------------------------
    def staff(self, name, type="engineer", **fields) -> Rec:
        return self.add("STAFF", name=name, type=type, **fields)

    def room(self, facility_t=None, facility=None, *, slots=(), upgrades=(), **fields) -> Rec:
        """Add a ROOM with its R_STAFF slots (dicts for r_staff) and R_UPGRADE rows ((upgrade, upgrade_t[, status]))."""
        if facility_t is not None:
            fields.setdefault("facility_t", facility_t)
            fields.setdefault("facility", facility)
            fields.setdefault("state", "facility" if fields.get("row", -1) != -1 else "core")
            fields.setdefault("queue", "")
        r = self.add("ROOM", **fields)
        for i, sl in enumerate(slots):
            self.r_staff(r, i, **sl)
        for u in upgrades:
            self.add("R_UPGRADE", r, upgrade=u[0], upgrade_t=u[1], status=u[2] if len(u) > 2 else "installed")
        return r

    def r_staff(self, room, slot, unit=None, **fields) -> Rec:
        """Add an R_STAFF slot. unit: a SOLDIER or STAFF record; leave it out for an empty slot."""
        if unit is not None:
            label = unit["name"] if unit.type == "STAFF" else f"{unit['rank']} {unit['name']}"
            fields.update(unit=label, unit_id=unit["id"])
            if unit.type == "STAFF":
                fields.setdefault("skill", unit["skill"])
        elif not fields.get("locked"):
            fields.setdefault("empty", 1)
            fields.setdefault("candidates", "")
        return self.add("R_STAFF", room, slot=slot, **fields)

    # --- helpers: missions -----------------------------------------------------------------------
    def mission(self, mission, mission_t, source_t="MissionSource_GuerillaOp", *, region_t=None, rewards=(),
                sitreps=(), dark_event=None, chosen=None, chosen_pct=None, chosen_spawns=None, enemies=None,
                **fields) -> Rec:
        """Add a MISSION and its sub-records.

        rewards: (reward, reward_t) or a dict of M_REWARD fields (unit rewards add unit_id, rank, class, class_t).
        sitreps: (sitrep, sitrep_t, negative, desc), or "hidden" for one hidden line.
        dark_event: a DARK_EVENT record, (de, de_t, summary, pre) or "hidden"; the last two add a pending
        DARK_EVENT (secret for "hidden") that M_DARKEVENT.de_id points to.
        chosen: a CHOSEN record or chosen_t; chosen_pct / chosen_spawns fill M_CHOSEN appear_pct / spawns.
        enemies: "not_cached", "no_shadow_chamber", or a dict of M_ENEMIES fields where types is a list of
        (name, template) and unknown is the number of unseen types.
        """
        fields.setdefault("source", SOURCES.get(source_t, ""))
        if region_t is not None:
            fields.setdefault("region", REGIONS[region_t][1])
            fields.setdefault("region_t", region_t)
        rewards = [r if isinstance(r, dict) else {"reward": r[0], "reward_t": r[1]} for r in rewards]
        if rewards and "reward" not in fields:
            fields["reward"] = rewards[0]["reward"]
        m = self.add("MISSION", mission=mission, mission_t=mission_t, source_t=source_t, **fields)
        for r in rewards:
            self.add("M_REWARD", m, **r)
        if sitreps == "hidden":
            self.add("M_SITREP", m, hidden=1)
        else:
            for sr in sitreps:
                self.add("M_SITREP", m, sitrep=sr[0], sitrep_t=sr[1], negative=sr[2], desc=sr[3])
        if dark_event is not None:
            if isinstance(dark_event, Rec):
                de, pre = dark_event, dark_event.get("summary", "")
            elif dark_event == "hidden":
                de, pre = self.dark_event(None, secret=True), ""
            else:
                de, pre = self.dark_event(dark_event[0], dark_event[1], dark_event[2]), dark_event[3]
            if de.get("secret") == "1":
                self.add("M_DARKEVENT", m, hidden=1, de=de["de"], de_t="HIDDEN", pre="", de_id=de["de_id"])
            else:
                self.add("M_DARKEVENT", m, hidden=0, de=de["de"], de_t=de["de_t"], summary=de.get("summary", ""),
                         pre=pre, de_id=de["de_id"])
        if chosen is not None:
            ct = chosen if isinstance(chosen, str) else chosen["chosen_t"]
            cf = {"chosen": CHOSEN[ct][1], "class": CHOSEN[ct][3], "chosen_t": ct, "appear_pct": chosen_pct,
                  "spawns": chosen_spawns}
            self.add("M_CHOSEN", m, **cf)
        if isinstance(enemies, str):
            self.add("M_ENEMIES", m, status=enemies)
        elif enemies is not None:
            e = dict(enemies)
            types = e.pop("types", [])
            unknown = e.pop("unknown", 0)
            names = [t[0] for t in types]
            crew = ", ".join(names + ["未知"] * unknown)
            count = e.pop("count", max(len(types) + unknown, 1) * 2)
            self.add("M_ENEMIES", m, status="ok", count=count, shadow_count=e.pop("shadow_count", count),
                     shadow_crew=e.pop("shadow_crew", crew), types=",".join(names),
                     types_t=",".join(t[1] for t in types), unknown_types=unknown,
                     crew_t=e.pop("crew_t", ",".join([t[1] for t in types] + ["Unknown"] * unknown)), **e)
        return m

    # --- helpers: covert actions -----------------------------------------------------------------
    def covert(self, action, action_t, faction_t="Faction_Reapers", *, risks=(), staff=(), costs=(), **fields) -> Rec:
        """Add a COVERT with CA_STAFF (dicts for ca_staff) and CA_COST (dicts of CA_COST fields).

        risks: (risk_t, level 0-2) pairs, written as both risks and risks_t; an ambush risk also
        writes ambush=1, as the exporter does (CovertAction.HasAmbushRisk).
        """
        fields.setdefault("faction", FACTIONS[faction_t][1])
        fields.setdefault("faction_t", faction_t)
        if fields.get("status", "available") != "in_progress":
            fields.setdefault("can_begin", 1)
        if risks:
            fields.setdefault("risks", ", ".join(f"{RISKS[t]}: {RISK_LEVELS[lv]}" for t, lv in risks))
            fields.setdefault("risks_t", ",".join(f"{t}:{lv}" for t, lv in risks))
            if any(t == "CovertActionRisk_Ambush" for t, _ in risks):
                fields.setdefault("ambush", 1)
        c = self.add("COVERT", action=action, action_t=action_t, **fields)
        for i, sl in enumerate(staff):
            self.ca_staff(c, i, **sl)
        for i, co in enumerate(costs):
            self.add("CA_COST", c, slot=i, **co)
        return c

    def ca_staff(self, action, slot, *, required=True, unit=None, min_rank=0, req_class_t=None, label=None,
                 **fields) -> Rec:
        """Add a CA_STAFF slot; unit is a SOLDIER or STAFF record, or None for an empty slot.

        An empty soldier slot gets candidates from the soldiers added so far, unless the caller passes them:
        in the barracks (hq_status eStatus_Active), mental state Ready, not robotic, rank and class as the slot
        requires (FORMAT.md CA_STAFF).
        """
        fields["required" if required else "optional"] = 1
        if unit is not None:
            lab = unit["name"] if unit.type == "STAFF" else f"{unit['rank']} {unit['name']}"
            fields.update(unit=lab, unit_id=unit["id"])
            if unit.type == "SOLDIER" and action.get("status") == "in_progress" and action.get("hours") is not None:
                # The barracks status shows the action's hours left as days rounded up (GetStatusStringsSeparate).
                unit.fields.update(status_n=-(-int(action["hours"]) // 24), status_unit="天")
        else:
            base = CLASSES[req_class_t][0] if req_class_t else "士兵"
            fields.update(empty=1, label=label or (base + (f" [{RANKS[min_rank]}+]" if min_rank else "")))
            if min_rank:
                fields["min_rank"] = min_rank
            if req_class_t:
                fields["req_class_t"] = req_class_t
            if "candidates" not in fields:
                ok = [s["id"] for s in self.sections["soldiers"] if s.type == "SOLDIER"
                      and fields.get("type", "soldier") == "soldier" and s.get("captured") != "1"
                      and s["hq_status"] == "eStatus_Active" and s["mental_t"] == "eMentalState_Ready"
                      and s["char_t"] != "SparkSoldier" and int(s["rank_n"]) >= min_rank
                      and (req_class_t is None or s["class_t"] == req_class_t)]
                fields["candidates"] = ",".join(ok)
        return self.add("CA_STAFF", action, slot=slot, **fields)

    # --- helpers: threats ------------------------------------------------------------------------
    def chosen(self, chosen_t, known=1, *, traits=(), **fields) -> Rec:
        """Add a CHOSEN with CHOSEN_TRAIT rows.

        traits: (kind, trait, trait_t, desc), or (kind, None) for a trait not yet revealed.
        kn_score defaults to knowledge_pct on the raw scale and kn_delta to 0 (nothing gained this month).
        kn_level defaults to the level kn_score falls in (DEFAULTS RULES.kn_levels); pass it to model a
        Chosen whose knowledge rose past its level's top this month (the level changes at the month end).
        """
        cid, name, nick, cclass, rival = CHOSEN[chosen_t]
        if not known:
            return self.add("CHOSEN", chosen_id=cid, known=0)
        f = dict(chosen=name, nickname=nick, chosen_t=chosen_t, knowledge_pct=20, encounters=1, extracts=0,
                 captured=0, action="", action_t="None", hunt_stage=0, rival_faction=FACTIONS[rival][1],
                 rival_faction_t=rival, appear_pct=0, missions_since=1)
        f["class"] = cclass
        f.update(fields)
        if not f.get("defeated"):
            tops = [int(x) for x in DEFAULTS["RULES"]["kn_levels"].split(",")]
            # kn_score is knowledge_pct back on the raw scale (percent of the raider top); no gain this month.
            score = int(f.get("kn_score", round(int(f["knowledge_pct"]) * tops[-1] / 100)))
            if "kn_level" not in f:
                f["kn_level"] = next((i for i, top in enumerate(tops) if score <= top), len(tops) - 1)
            f.setdefault("kn_score", score)
            f.setdefault("kn_delta", 0)
        c = self.add("CHOSEN", chosen_id=cid, known=1, **f)
        slots = {}
        for t in traits:
            kind = t[0]
            slot = slots.get(kind, 0)
            slots[kind] = slot + 1
            if t[1] is None:
                self.add("CHOSEN_TRAIT", c, kind=kind, slot=slot, hidden=1)
            else:
                self.add("CHOSEN_TRAIT", c, kind=kind, slot=slot, trait=t[1], trait_t=t[2], desc=t[3])
        return c

    def doom_source(self, mission, doom=1) -> Rec:
        return self.add("DOOM_SOURCE", mission_id=mission["id"], source_t=mission["source_t"],
                        region=mission.get("region", ""), doom=doom)

    def dark_event(self, de, de_t=None, summary="", *, secret=False, **fields) -> Rec:
        if secret:
            fields.setdefault("cost", "20 情报")
            fields.setdefault("cost_t", "Intel:20")
            fields.setdefault("afford", 1)
            return self.add("DARK_EVENT", de="隐藏事件", secret=1, **fields)
        return self.add("DARK_EVENT", de=de, de_t=de_t, summary=summary, **fields)

    # --- helpers: resistance ---------------------------------------------------------------------
    def world(self, levels, *, hq="WorldRegion_WestAS", chosen_regions=None, scanning=None, outpost_researched=True,
              intel=95, free_contacts=2):
        """Add CONTINENT and REGION records for the whole map.

        levels: region_t -> locked / unlocked / contact / outpost; unlisted regions next to a contacted
        region are unlocked, others locked. chosen_regions: region_t -> chosen_t, shown on contacted
        regions. scanning: (region_t, "contact"|"outpost", hours).
        """
        levels = dict(levels)
        levels.setdefault(hq, "outpost")
        by_id = {v[0]: t for t, v in REGIONS.items()}
        contacted = {t for t, lv in levels.items() if lv in ("contact", "outpost")}
        for t, (_, _, _, linked, _, _) in REGIONS.items():
            if t not in levels:
                levels[t] = "unlocked" if any(by_id[x] in contacted for x in linked) else "locked"
        shown = {REGIONS[t][2] for t in contacted}
        for cid, name, ct, (bonus, bonus_t, summary) in CONTINENTS:
            regions = [t for t, v in REGIONS.items() if v[2] == cid]
            if cid in shown:
                n = sum(1 for t in regions if levels[t] == "outpost")
                res = sum(1 for t in regions if levels[t] in ("contact", "outpost"))
                self.add("CONTINENT", continent_id=cid, continent=name, continent_t=ct,
                         res_level=f"{res}/{len(regions)}", relays=f"{n}/{max(1, len(regions) // 2)}", bonus=bonus,
                         bonus_t=bonus_t, bonus_summary=summary, bonus_active=int(res == len(regions)))
            else:
                self.add("CONTINENT", continent_id=cid, continent=name, continent_t=ct, hidden=1,
                         hidden_bonus=bonus, hidden_bonus_t=bonus_t, hidden_bonus_summary=summary)
        chosen_regions = chosen_regions or {}
        for t, (rid, name, cid, linked, cost, supply) in REGIONS.items():
            lv = levels[t]
            f = dict(region_id=rid, region=name, region_t=t, continent_id=cid, level=lv,
                     linked=",".join(str(x) for x in linked))
            if t == hq:
                f["res_hq"] = 1
            if lv in ("contact", "outpost"):
                f["supply"] = supply * (2 if lv == "outpost" else 1)
                if t in chosen_regions:
                    ct = chosen_regions[t]
                    f.update(chosen=CHOSEN[ct][3], chosen_t=ct)
            if scanning and scanning[0] == t:
                f.update(scan=scanning[1], scan_hours=scanning[2], scan_days=-(-scanning[2] // 24))
            elif lv == "unlocked":
                f.update(next="contact", cost=f"{cost} 情报", cost_t=f"Intel:{cost}", afford=int(intel >= cost),
                         has_capacity=int(free_contacts > 0), next_days="5-7", supply_after=supply)
            elif lv == "contact" and outpost_researched:
                f.update(next="outpost", cost="150 补给", cost_t="Supplies:150", afford=0, next_days="4-6",
                         supply_after=supply + 20)
            self.add("REGION", **f)

    def faction(self, faction_t, known=1, **fields) -> Rec:
        fid, name, fname, hero_t = FACTIONS[faction_t]
        if not known:
            return self.add("FACTION", faction_id=fid, known=0)
        f = dict(faction=name, faction_t=faction_t, faction_name=fname, influence="中", influence_level=1,
                 order_slots=1, hero_class=CLASSES[hero_t][0], hero_class_t=hero_t)
        f.update(fields)
        return self.add("FACTION", faction_id=fid, known=1, **f)

    def event(self, text, kind="other", hours=24, **fields) -> Rec:
        if int(hours) < 0:
            fields.setdefault("days", None)
        return self.add("EVENT", text=text, kind=kind, hours=hours, **fields)

    # --- helpers: projects (planning) ------------------------------------------------------------
    def project(self, kind, pj, pj_t, *, alts=(), **fields) -> Rec:
        """Add a PJ; alts are dicts of PJ_ALT fields (i is filled from the position)."""
        p = self.add("PJ", kind=kind, pj=pj, pj_t=pj_t, **fields)
        for i, a in enumerate(alts):
            self.add("PJ_ALT", p, i=i, **a)
        return p


class MockLog:
    """A Launch.log holding exports and SKIP / PHASE lines, in the order they were added."""

    def __init__(self, opened: datetime | None = None, spec=None, start=50.0):
        self.spec = spec if spec is not None else load_spec()
        self._spec = _Spec(self.spec)
        self.items = []   # (seconds since the log opened, [line bodies])
        self.t = start
        self.opened = opened
        self.seq = 0
        self.campaign = DEFAULTS["CAMPAIGN"]["campaign"]
        self.date = "unknown"

    def next_seq(self):
        self.seq += 1
        return self.seq

    def records(self):
        return []

    def export(self, ex: MockExport, gap=5.0):
        """Append an export; its seq is the next one in this log unless it set seq itself."""
        seq = ex.seq if ex.seq is not None else self.seq + 1
        self.seq = max(self.seq, int(seq))
        if ex.realtime is None:
            ex.realtime = int(self.t)
        self.items.append((self.t, ex.bodies(seq)))
        self.campaign = ex.campaign_fields.get("campaign", self.campaign)
        self.date = ex.date
        self.t += gap

    def skip(self, gap=2.0, **fields):
        self.items.append((self.t, [self._spec.render("SKIP", self._spec.build("SKIP", fields, self))]))
        self.t += gap

    def phase(self, gap=2.0, mission=None, **fields):
        """Append a PHASE line; mission is a MISSION record whose op and id fill mission and mission_id."""
        if mission is not None:
            fields.setdefault("mission", mission["op"])
            fields.setdefault("mission_id", mission["id"])
        self.items.append((self.t, [self._spec.render("PHASE", self._spec.build("PHASE", fields, self))]))
        self.t += gap

    def text(self) -> str:
        opened = self.opened or (datetime.now() - timedelta(seconds=self.t + 60))
        out = [f"Log: Log file open, {opened:%m/%d/%y %H:%M:%S}", "Init: mock log written by xse_mock.py"]
        for t, bodies in self.items:
            out += [f"[{t:07.2f}] XSE: XSE|{b}" for b in bodies]
        out.append(f"[{self.t:07.2f}] Log: end of mock log")
        return "\n".join(out) + "\n"

    def write(self, path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(self.text().encode("utf-8"))
        return p


# --- checks and spoiler stripping ------------------------------------------------------------

def check(text: str):
    """Run tools/xse_format.py's checker on log text; return (report_lines, error_count)."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import xse_format as xf
    return xf.Checker(xf.load_spec(xf.SPEC_PATH)).run(text)


_XSE_PREFIX = re.compile(r"^((?:\[[^\]]*\] )?XSE: XSE\|)(.*)$")


def strip_spoilers(log_text: str, spec=None) -> str:
    """Return log_text without spoilers: drop spoilerRecord lines, remove spoiler fields, recount END lines.

    SECTION counts stay: no section counts a spoiler record. The result is not a valid export when a
    spoiler field is required (such as M_ENEMIES.count); this is expected.
    """
    spec = spec if spec is not None else load_spec()
    recs = spec["records"]
    out, n = [], None
    for line in log_text.split("\n"):
        cr = line.endswith("\r")
        m = _XSE_PREFIX.match(line.rstrip("\r"))
        if not m:
            out.append(line)
            continue
        prefix, payload = m.groups()
        rtype, *parts = payload.split("|")
        d = recs.get(rtype, {})
        if d.get("spoilerRecord"):
            continue
        drop = set(d.get("spoiler", []))
        parts = [p for p in parts if p.split("=", 1)[0] not in drop]
        if rtype == "BEGIN":
            n = 0
        if n is not None:
            n += 1
        if rtype == "END" and n is not None:
            parts = [f"lines={n}" if p.startswith("lines=") else p for p in parts]
            n = None
        out.append(prefix + "|".join([rtype] + parts) + ("\r" if cr else ""))
    return "\n".join(out)


# --- a standard mid-game base ----------------------------------------------------------------

WEAPON_CLASSES = {"rifle": "Specialist,PsiOperative,Rookie", "shotgun": "Ranger", "sniper_rifle": "Sharpshooter",
                  "cannon": "Grenadier"}


def _inventory(ex, *, extra=()):
    for item, t, cat, wcat, tier in (
            ("XPad", "XPad", "Tech", "Utility", -1), ("突击步枪", "AssaultRifle_CV", "Weapon", "rifle", 0),
            ("磁力步枪", "AssaultRifle_MG", "Weapon", "rifle", 2), ("碎片枪", "Shotgun_MG", "Weapon", "shotgun", 2),
            ("磁力狙击步枪", "SniperRifle_MG", "Weapon", "sniper_rifle", 2),
            ("磁力加农炮", "Cannon_MG", "Weapon", "cannon", 2),
            ("破片手雷", "FragGrenade", "grenade", "grenade", 0), ("闪光弹", "FlashbangGrenade", "grenade", "grenade", 0),
            ("烟雾弹", "SmokeGrenade", "grenade", "grenade", 0), ("医疗包", "Medikit", "heal", "medikit", 0),
            ("凯芙拉护甲", "KevlarArmor", "Armor", None, 0), ("掠食者护甲", "MediumPlatedArmor", "Armor", None, 1)):
        f = dict(item=item, item_t=t, qty="inf", cat=cat, tier=tier, infinite=1)
        if wcat:
            f["weapon_cat"] = wcat
        if cat == "Weapon":
            f.update(upg_slots=1 if t.endswith("_CV") else 2, upg_used=0)
            cls = WEAPON_CLASSES[wcat].split(",")
            f.update(classes=",".join(CLASSES[c][0] for c in cls), classes_t=",".join(cls))
        ex.add("INV", **f)
    for item, t, qty in (("变种人士兵尸体", "CorpseAdventTrooper", 6), ("灰人尸体", "CorpseSectoid", 3),
                         ("变种人强袭枪兵尸体", "CorpseAdventStunLancer", 1), ("毒蛇怪尸体", "CorpseViper", 2),
                         ("变种人数据存储装置", "AdventDatapad", 1)):
        ex.add("INV", item=item, item_t=t, qty=qty, cat="Resource", tier=0)
    for row in extra:
        ex.add("INV", **row)


def _research(ex, *, project=True):
    ex.add("RESEARCH", science=50, shadow_chamber=1)
    if project:
        ex.add("R_PROJECT", tech="解剖变种人强袭枪兵", tech_t="AutopsyAdventStunLancer", hours=60, pct=39, autopsy=1)
    ex.add("R_AVAIL", tech="电浆武器", tech_t="PlasmaRifle", hours=240, cost="5 超铀水晶, 5 外星合金",
           cost_t="EleriumDust:5,AlienAlloy:5", tier=3,
           summary="电浆武器的能量能够\n撕裂外星装甲 | 需要大量合金。")
    ex.add("R_AVAIL", tech="变种人数据存储装置破译", tech_t="Tech_AdventDatapad", hours=36, cost="1 变种人数据存储装置",
           cost_t="AdventDatapad:1", tier=3, repeatable=1, summary="取出数据存储装置里的情报。")
    for tech, t in (("模块化武器", "ModularWeapons"), ("磁力武器", "MagnetizedWeapons"), ("外星生化学", "AlienBiotech"),
                    ("反抗军通讯", "ResistanceCommunications")):
        ex.add("R_DONE", tech=tech, tech_t=t)


def _proving_ground(ex, *, built=True):
    if not built:
        ex.set_status("proving_ground", "no_facility")
        return
    ex.add("PG", rate=10, discount_pct=0)
    ex.add("PG_QUEUE", tech="实验榴弹", tech_t="ExperimentalGrenade", hours=31, pct=40)
    ex.add("PG_AVAIL", tech="蜘蛛护甲", tech_t="SpiderSuit", cost="2 变种人强袭枪兵尸体, 1 超铀核心, 4 外星合金",
           cost_t="CorpseAdventStunLancer:2,EleriumCore:1,AlienAlloy:4", afford=0, can_start=0, repeatable=1,
           summary="轻型护甲原型。")


def _build_items(ex):
    ex.add("ENGINEERING", engineering=45)
    ex.add("BUILD", tab="misc", item="纳米急救包", item_t="NanoMedikit", cat="heal", owned=1,
           cost="1 毒蛇怪尸体, 50 补给", cost_t="CorpseViper:1,Supplies:50", afford=0, can_build=0)
    ex.add("BUILD", tab="weapon", item="电浆长矛升级图纸", item_t="SniperRifle_BM_Schematic", cat="weapon", tier=4,
           cost="150 补给, 10 外星合金", cost_t="Supplies:150,AlienAlloy:10", afford=1, can_build=1, one_time=1)


def _avenger(ex, *, ring=True, gts=True, pg=True, psi=False, comms=True, engineers=4, at=None, psi_trainee=None,
             ring_empty=False):
    """Add AVENGER, STAFF, ROOM and R_STAFF for the Avenger; return the STAFF records and rooms by facility_t.

    psi_trainee: a SOLDIER placed in the first Psi Lab soldier slot. ring_empty: leave the Resistance Ring's
    engineer slot empty; its candidates are the engineers not placed yet.
    """
    av = dict(construction_rate=5, power="40/51")
    if at is not None:
        av.update(at_id=at[0], at_kind=at[1])
    ex.add("AVENGER", **av)
    shen = ex.staff("莉莉 沈", "engineer", char_t="HeadEngineer", assignable=0, head=1)
    tygan = ex.staff("理查德 泰根", "scientist", char_t="HeadScientist", skill=10, assignable=0, head=1)
    engs = [ex.staff(n, "engineer") for n in ("Raul Dominguez", "Galina Popova", "Janus Dekker", "Kong Hu",
                                               "Vanya Lin", "Mei Tanaka")[:engineers]]
    for n in ("Ada Okafor", "Ilse Brandt", "陈 静"):
        ex.staff(n, "scientist")
    out = {"shen": shen, "tygan": tygan, "engineers": engs}
    for i, (name, t) in enumerate((("指挥官舱室", "CommandersQuarters"), ("研究", "PowerCore"), ("军械库", "Hangar"))):
        ex.room(t, name, map=i, power=15 if t == "PowerCore" else -1)
    grid = []
    if gts:
        grid.append(("OfficerTrainingSchool", "游击战术学校", -3, 25, [dict(type="soldier", slot_t="OTSStaffSlot")]))
    if ring:
        grid.append(("ResistanceRing", "反抗军议事厅", -7, 80,
                     [dict(type="engineer", slot_t="ResistanceRingStaffSlot")]))
    if pg:
        grid.append(("ProvingGround", "试验场", -3, 25, [dict(type="engineer", slot_t="ProvingGroundStaffSlot")]))
    if comms:
        grid.append(("ResistanceComms", "反抗军通讯", -3, 25,
                     [dict(type="engineer", slot_t="ResCommsStaffSlot"),
                      dict(type="engineer", slot_t="ResCommsBetterStaffSlot", locked=1)]))
    if psi:
        grid.append(("PsiChamber", "灵能实验室", -5, 55,
                     [dict(type="engineer", slot_t="PsiChamberScientistStaffSlot"),
                      dict(type="soldier", slot_t="PsiChamberSoldierStaffSlot"),
                      dict(type="soldier", slot_t="PsiChamberSoldierStaffSlot", locked=1)]))
    grid.append(("PowerRelay", "电力中继器", 15, 10, [dict(type="engineer", slot_t="PowerRelayStaffSlot"),
                                                      dict(type="engineer", slot_t="PowerRelayStaffSlot", locked=1)]))
    free = list(engs)
    for i, (t, name, power, upkeep, slots) in enumerate(grid):
        r = ex.room(t, name, map=3 + i, row=i // 3, col=i % 3, power=power, upkeep=upkeep)
        out[t] = r
        for j, sl in enumerate(slots):
            sl = dict(sl)
            if (sl["type"] == "engineer" and not sl.get("locked") and free and t != "ResistanceComms"
                    and not (ring_empty and t == "ResistanceRing")):
                e = free.pop(0)
                e.fields.update(status="busy", status_text="忙碌中", location=name, slot_t=sl["slot_t"],
                                room_id=r["room_id"])
                ex.r_staff(r, j, unit=e, bonus="效果提升", **sl)
            elif sl["slot_t"] == "PsiChamberSoldierStaffSlot" and not sl.get("locked") and psi_trainee is not None:
                ex.r_staff(r, j, unit=psi_trainee, bonus="灵魂之火训练中", **sl)
                psi_trainee = None
            else:
                if not sl.get("locked") and sl["type"] == "engineer":
                    sl.setdefault("candidates", ",".join(e["id"] for e in free))
                ex.r_staff(r, j, **sl)
    nxt = 3 + len(grid)
    ex.add("ROOM", map=nxt, row=3, col=0, state="empty", power_coil=1, feature="已防护的电力线圈",
           feature_t="SpecialRoomFeature_PowerCoil")
    ex.add("ROOM", map=nxt + 1, row=3, col=1, state="feature", feature="外星残骸",
           feature_t="SpecialRoomFeature_AlienMachinery", clear="挖掘", cost="25 补给", cost_t="Supplies:25", afford=1,
           meets_req=1, build_slots=2, hours=240, days=10, time="10 天", clear_hours=240, clear_days=10)
    if not ring:
        ex.add("FAC_BUILD", facility="反抗军议事厅", facility_t="ResistanceRing", cost="150 补给", cost_t="Supplies:150",
               power=-7, upkeep=80, unique=1, summary="加快隐秘行动，增加派系影响力。")
    if not psi:
        ex.add("FAC_BUILD", facility="灵能实验室", facility_t="PsiChamber", cost="175 补给, 5 超铀水晶",
               cost_t="Supplies:175,EleriumDust:5", afford=0, can_build=0, power=-5, upkeep=55, unique=1,
               req="需要研究：灵能学")
    return out


def _gts(ex, *, built=True, squad_size=2):
    if not built:
        ex.set_status("gts", "no_facility")
        return
    for i, (name, t) in enumerate((("小队规模Ⅰ", "SquadSizeIUnlock"), ("小队规模Ⅱ", "SquadSizeIIUnlock"))):
        if i < squad_size:
            ex.add("GTS_UNLOCK", unlock=name, unlock_t=t, purchased=1, summary="出击人数 +1。")
        else:
            ex.add("GTS_UNLOCK", unlock=name, unlock_t=t, cost="100 补给", cost_t="Supplies:100", afford=0, can_buy=0,
                   req="军衔：中士", summary="出击人数 +1。")
    ex.add("GTS_UNLOCK", unlock="神枪手：致命一击", unlock_t="HitWhereItHurtsUnlock", cost="75 补给",
           cost_t="Supplies:75", afford=1, can_buy=1, req="", classes="神枪手", classes_t="Sharpshooter",
           summary="获得额外10%的暴击率。")


# Resistance order cards: card_t -> (name, faction_t, summary as the CN client writes it).
CARDS = {
    "ResCard_GuardianAngels": ("重重护卫", "Faction_Reapers", "隐秘行动将不会遭到伏击。"),
    "ResCard_VolunteerArmy": ("志愿军人", "Faction_Reapers", "每次任务都有可能出现一个加入XCOM小队的反抗军士兵。"),
    "ResCard_DecoysAndDeceptions": ("兵者诡道", "Faction_Skirmishers", "天选者取得的所有情报减少33%。"),
    "ResCard_ResistanceRisingII": ("义军崛起II", "Faction_Reapers", "+2反抗军联络点数。"),
}


def _card(card_t):
    name, faction_t, summary = CARDS[card_t]
    return dict(card=name, card_t=card_t, card_faction_t=faction_t, summary=summary)


def _resistance(ex, *, levels=None, contacts="5/7", month_end_h=386, covert_started=1,
                factions=("Faction_Reapers", "Faction_Skirmishers", "Faction_Templars"), unknown_factions=(),
                chosen_regions=None, intel=95, hand="ResCard_ResistanceRisingII", wild2=None, ambush_safe_h=None):
    """Add RES_NETWORK, the world, factions, order slots and the hand.

    hand: card_t of the card in hand. wild2: card_t for the second wild slot (empty by default).
    ambush_safe_h: hours left on the ambush safeguard (RES_NETWORK).
    """
    ex.add("RES_NETWORK", contacts=contacts, contact_researched=1, outpost_researched=1, month_end_h=month_end_h,
           covert_started_this_month=covert_started, ambush_safe_h=ambush_safe_h)
    used, cap = (int(x) for x in contacts.split("/"))
    ex.world(levels or {"WorldRegion_WestAS": "outpost", "WorldRegion_NorthAS": "contact",
                        "WorldRegion_EastAS": "contact", "WorldRegion_SouthAS": "contact",
                        "WorldRegion_WestNA": "contact"},
             chosen_regions=chosen_regions, free_contacts=cap - used, intel=intel)
    for t in factions:
        ex.faction(t)
    for t in unknown_factions:
        ex.faction(t, known=0)
    ex.add("R_ORDER", column="wild", slot=0, card="一丝不落", card_t="ResCard_Scavengers",
           card_faction_t="Faction_Reapers", summary="扫描谣传获得的资源奖励翻倍。")
    if wild2:
        ex.add("R_ORDER", column="wild", slot=1, **_card(wild2))
    else:
        ex.add("R_ORDER", column="wild", slot=1, empty=1)
    if "Faction_Reapers" in factions:
        ex.add("R_ORDER", column="Faction_Reapers", slot=0, **_card("ResCard_VolunteerArmy"))
    ex.add("R_HAND", **_card(hand))


def _recruits(ex):
    for name, country, ct, will, ci, cit in (
            ("Pieter De Graf", "荷兰", "Country_Netherlands", 37, "标准", "eComInt_Standard"),
            ("Hadar Hadad", "以色列", "Country_Israel", 45, "高于平均", "eComInt_AboveAverage"),
            ("王 磊", "中国", "Country_China", 52, "天才", "eComInt_Genius")):
        ex.add("RECRUIT", name=name, country=country, country_t=ct, will=will, comint=ci, comint_t=cit)


def _scan_sites(ex, *, bm_site=True):
    """Add SCAN_SITE rows; return the black market's site_id, or None when it is not in the scan bar."""
    ex.add("SCAN_SITE", kind="faction_hq", name="死神总部", continent="亚洲", continent_id=39, faction_id=356,
           faction_t="Faction_Reapers", mode="获得情报", mode_t="ResistanceMode_Intel", scan_h=17, scan_days=1, pct=64)
    ex.add("SCAN_SITE", kind="supply_drop", name="空投补给", continent="亚洲", continent_id=39, supplies=175,
           next_supplies=59, scans_done=0, scans_total=3, scan_h=24, scan_days=3, pct=0)
    ex.add("SCAN_SITE", kind="poi", name="孤立避难所", continent="亚洲", continent_id=39, poi_t="POI_Alloys",
           reward="外星合金", reward_t="Reward_Alloys", reward_amount="103 外星合金", despawn_h=161, scan_h=126,
           scan_days=6, pct=0)
    ex.add("SCAN_SITE", kind="poi", name="特别行动小组", continent="北美洲", continent_id=36, poi_t="POI_Soldier",
           reward="士兵", reward_t="Reward_Soldier", reward_amount="上尉 Elena Ilyushina - 专家", despawn_h=51,
           scan_h=127, scan_days=6, pct=0)
    if not bm_site:
        return None
    return ex.add("SCAN_SITE", kind="black_market", name="黑市", continent="亚洲", continent_id=39, open=1)["site_id"]


def _black_market(ex, site_id, state):
    if state == "open":
        ex.add("BLACK_MARKET", site_id=site_id, state="open", new_goods=1)
        ex.add("BM_BUY", name="39 超铀水晶", target_t="EleriumDust", qty=39, cost="35 情报", cost_t="Intel:35",
               desc="闪耀的尘土。")
        ex.add("BM_SELL", item="外星合金", item_t="AlienAlloy", qty=56, interest=1, price=6)
        ex.add("BM_SELL", item="头颅接入器", item_t="SKULLJACK", qty=2, price_pending=1)
        return
    ex.add("BLACK_MARKET", site_id=site_id if site_id is not None else 9154, state=state,
           **({"appear_h": 212} if state == "hidden" else {}))
    ex.add("BM_BUY_HIDDEN", name="1 终极瞄准镜", target_t="AimUpgrade_Sup", qty=1, cost="20 情报", cost_t="Intel:20",
           desc="给你的武器加点料。")
    ex.add("BM_SELL_HIDDEN", item="外星合金", item_t="AlienAlloy", qty=56, interest=1, price=7)


# Display names of the cost materials the mock projects use, as the CN client's XComGame.chn names them
# (X2ItemTemplate FriendlyName). PJ and PJ_REPEAT carry them in cost_n, in cost_t order.
MATERIALS = {
    "Supplies": "补给", "AlienAlloy": "外星合金", "EleriumDust": "超铀水晶", "EleriumCore": "超铀核心",
    "CorpseViper": "毒蛇怪尸体", "CorpseGatekeeper": "看门人外壳", "CorpseAdventTrooper": "变种人士兵尸体",
    "AdventDatapad": "变种人数据存储装置",
}


def _cost_n(cost_t):
    return ",".join(MATERIALS[part.rsplit(":", 1)[0]] for part in cost_t.split(","))


def _projects(ex):
    """Add the projects section: one-time projects of every kind, a PJ_ALT, and repeatable PJ_REPEAT rows.
    Display names are the CN client's (XComGame.chn; CorpseViperKing from DLC_2's XcomGame.chn)."""
    def project(kind, pj, t, cost_t="", **fields):
        if cost_t:
            fields.update(cost_t=cost_t, cost_n=_cost_n(cost_t))
        ex.project(kind, pj, t, **fields)

    project("lab", "解剖毒蛇怪", "AutopsyViper", "CorpseViper:1", autopsy=1,
            alts=[dict(req_item="毒蛇怪国王尸体", req_item_t="CorpseViperKing", meets=0)])
    project("lab", "灵能", "Psionics", visible=0, meets_req=0, unmet="tech", req_tech="解剖灰人",
            req_tech_t="AutopsySectoid")
    project("lab", "解剖看门人", "AutopsyGatekeeper", "CorpseGatekeeper:1", visible=0, meets_req=0,
            unmet="item", req_item="看门人外壳", req_item_t="CorpseGatekeeper", autopsy=1)
    project("shadow", "外星人加密算法", "AlienEncryption", visible=0, meets_req=0, unmet="tech,item",
            req_tech="解剖变种人军官", req_tech_t="AutopsyAdventOfficer", req_item="原典脑", req_item_t="CorpseCyberus")
    project("pg", "E.X.O.护甲", "EXOSuit", "CorpseAdventTrooper:2,EleriumCore:1,AlienAlloy:4,EleriumDust:4")
    project("pg", "头颅接入器", "Skulljack", "Supplies:20", visible=0, meets_req=0, unmet="objective",
            req_obj="对变种人军官使用头颅接入器", req_obj_t="T1_M2_S3_SKULLJACKCaptain")
    project("schematic", "电浆长矛升级图纸", "SniperRifle_BM_Schematic", "Supplies:150,AlienAlloy:10,EleriumDust:10")
    project("schematic", "能量加农炮升级图纸", "Cannon_BM_Schematic", "Supplies:175,AlienAlloy:15,EleriumDust:15",
            visible=0, meets_req=0, unmet="tech", req_tech="光束加农炮", req_tech_t="HeavyPlasma")
    project("facility", "灵能实验室", "PsiChamber", "Supplies:175,EleriumDust:5", meets_req=0, unmet="tech",
            req_tech="灵能", req_tech_t="Psionics")
    project("upgrade", "额外的通讯站", "ResistanceComms_AdditionalCommStation", "Supplies:150,EleriumDust:15",
            fac="反抗军通讯", fac_t="ResistanceComms", fac_built=1)
    project("upgrade", "全息投影仪", "ResistanceRing_UpgradeII", "Supplies:125", visible=0, meets_req=0,
            unmet="facility,special", req_fac="反抗军议事厅", req_fac_t="ResistanceRing", special=1,
            special_fn="AreAllResistanceFactionsMet", fac="反抗军议事厅", fac_t="ResistanceRing", fac_built=0)
    for kind, pj, t, cost in (("pg", "实验榴弹", "ExperimentalGrenade", "EleriumCore:1"),
                              ("pg", "实验弹药", "ExperimentalAmmo", "EleriumCore:1"),
                              ("lab", "变种人数据存储装置破译", "Tech_AdventDatapad", "AdventDatapad:1"),
                              ("item", "纳米急救包", "NanoMedikit", "CorpseViper:1,Supplies:50"),
                              ("facility", "电力中继器", "PowerRelay", "Supplies:80")):
        ex.add("PJ_REPEAT", kind=kind, pj=pj, pj_t=t, cost_t=cost, cost_n=_cost_n(cost))


def _threats(ex, *, doom="5/12", fortress=1, facilities=(("WorldRegion_EastEU", 2),), avatar=None,
             dark_events=True, chosen=(), rules=True, chosen_since=3):
    """Add AVATAR, facility and fortress missions with DOOM_SOURCE, dark events, chosen and RULES.

    chosen: dicts of ex.chosen arguments, or chosen_t strings for chosen not yet met.
    chosen_since: AVATAR.chosen_missions_since, written when some Chosen has met XCOM (the Chosen are active);
    the default 3 is RULES.chosen_gap, so the gap does not hold appear_pct at 0.
    Return the facility MISSION records.
    """
    a = dict(doom=doom, facility_doom_h=294, fortress_doom_h=122, new_facility_weeks=3, retaliation_weeks=5)
    if any(isinstance(c, dict) for c in chosen):
        a["chosen_missions_since"] = chosen_since
    a.update(avatar or {})
    ex.add("AVATAR", **{k: v for k, v in a.items() if v is not None})
    fac = []
    for region_t, d in facilities:
        m = ex.mission("破坏外星人设施", "SabotageAlienFacility", "MissionSource_AlienNetwork", region_t=region_t,
                       op=f"{REGIONS[region_t][1]}暗影行动", enemies="no_shadow_chamber")
        fac.append((m, d))
    for m, d in fac:
        ex.doom_source(m, d)
    if fortress:
        f = ex.mission("突袭外星人要塞", "AssaultFortressLeadup", "MissionSource_Final", op="利维坦行动",
                       difficulty="极难", can_launch=0, locked=1, rewards=(("", "Reward_None"),),
                       enemies="not_cached")
        ex.doom_source(f, fortress)
    if dark_events:
        ex.dark_event("变种人密封式护甲", "DarkEvent_SealedArmor", "所有变种人士兵完全免疫毒素、火焰和冰冻之类的环境伤害。")
        ex.dark_event(None, secret=True)
        ex.dark_event("警戒", "DarkEvent_Vigilance", "外星人已经提高警觉。", list="active", chosen=1)
    for c in chosen:
        if isinstance(c, dict):
            ex.chosen(**c)
        else:
            ex.chosen(c, known=0)
    if rules:
        ex.add("RULES")
    return [m for m, _ in fac]


def _events(ex, *, covert=None, month_end_h=386, project=True):
    if project:
        ex.event("科技： 解剖变种人强袭枪兵", "science", 60)
    ex.event("试验场： 实验榴弹", "engineer", 31)
    if covert is not None:
        ex.event(covert["action"], "resistance", covert["hours"], action_id=covert["action_id"],
                 action_t=covert["action_t"])
    else:
        ex.event("没有进行中的隐秘行动", "resistance", -1, prompt=1)
    ex.event("空投补给", "resistance", month_end_h)


def _base(ex, *, ring=True, psi=False, bm="open", resources=None, research=True, covert_event=None,
          month_end_h=386, gts=True, pg=True, at=None, psi_trainee=None, ring_empty=False, **resistance):
    """Fill the sections a scenario does not focus on with a mid-game state.

    Adds RESOURCES, inventory (unless the scenario already did), research, proving ground, build items,
    facilities and staff, GTS, resistance, events, recruits, scan sites, black market and projects.
    """
    ex.add("RESOURCES", **(resources or {}))
    if not ex.sections["inventory"]:
        _inventory(ex)
    _research(ex, project=research)
    _proving_ground(ex, built=pg)
    _build_items(ex)
    rooms = _avenger(ex, ring=ring, psi=psi, gts=gts, pg=pg, at=at, psi_trainee=psi_trainee, ring_empty=ring_empty)
    _gts(ex, built=gts)
    _resistance(ex, month_end_h=month_end_h, **resistance)
    _events(ex, covert=covert_event, month_end_h=month_end_h, project=research)
    _recruits(ex)
    site = _scan_sites(ex, bm_site=bm in ("open", "needs_scan"))
    _black_market(ex, site, bm)
    _projects(ex)
    return rooms


# Invented soldier names; two are Chinese to exercise escaping.
NAMES = ["Ana Ruiz", "Kenji Sato", "Mira Novak", "Tomas Berg", "Lena Fischer", "Omar Haddad", "Yuki Tanaka",
         "Piotr Nowak", "Sofia Rossi", "Dmitri Volkov", "Aisha Bello", "Liam O'Connor", "陈 伟", "李 娜",
         "Nadia Kerr", "Hugo Lind", "Ines Duarte", "Rafael Costa", "Zara Quinn", "Felix Amari", "Greta Holm",
         "Jonas Weber", "Maya Patel", "Noah Brooks"]

NEG_TRAITS = {"FearOfPsionics": ("害怕灵能", "受到敌人灵能攻击有几率恐慌。"),
              "FearOfMecs": ("害怕MEC", "遭遇敌人MEC有几率恐慌。"),
              "FearOfVipers": ("害怕毒蛇怪", "遭遇敌方毒蛇有几率恐慌。")}


def _trait(t, perfect=0):
    return (NEG_TRAITS[t][0], t, NEG_TRAITS[t][1], perfect)


def _pending(t):
    return (NEG_TRAITS[t][0], t, NEG_TRAITS[t][1])


def _rolled(rank_n):
    return [dict(rank_n=rank_n + 1, branch=2, abil="爆炸护具", abil_t="BlastPadding", ap_cost=11)]


def _squad_world(screen, seq):
    """Build the squad-select world: Retaliation mission selected, 6 in squad, 14 others."""
    ex = MockExport(date="2035-10-02T02:15", screen=screen, seq=seq)
    _inventory(ex, extra=[
        dict(item="穿甲弹", item_t="APRounds", qty=1, cat="Ammo", tier=1),
        dict(item="毒液弹", item_t="VenomRounds", qty=2, cat="Ammo", tier=1),
        dict(item="电浆榴弹", item_t="AlienGrenade", qty=3, cat="grenade", weapon_cat="grenade", tier=2),
        dict(item="战场扫描器", item_t="BattleScanner", qty=2, cat="Tech", weapon_cat="Utility", tier=1),
        dict(item="模拟信标", item_t="MimicBeacon", qty=1, cat="Tech", weapon_cat="Utility", tier=1),
        dict(item="高级瞄准镜", item_t="AimUpgrade_Adv", qty=2, cat="Upgrade", tier=1),
        dict(item="扩展弹匣", item_t="ClipSizeUpgrade_Bsc", qty=1, cat="Upgrade", tier=0),
        dict(item="个人战斗芯片：高级适应 (+2 生命值)", item_t="RarePCSConditioning", qty=1, cat="CombatSim", tier=1),
        dict(item="个人战斗芯片：灵敏 (+1 移动力)", item_t="CommonPCSSpeed", qty=2, cat="CombatSim", tier=0),
        dict(item="电浆步枪", item_t="AssaultRifle_BM", qty="inf", cat="Weapon", weapon_cat="rifle", tier=4,
             infinite=1, upg_slots=3, upg_used=0, classes="专家,灵能兵,新兵", classes_t="Specialist,PsiOperative,Rookie"),
        dict(item="临时磁力步枪", item_t="TLE_AssaultRifle_MG", qty=1, cat="Weapon", weapon_cat="rifle", tier=2,
             modified=1, tle_lock=1, upgrades="高级瞄准镜", upgrades_t="AimUpgrade_Adv", classes="", classes_t=""),
    ])
    sq = "on_mission" if screen == "UISquadSelect" else "ready"
    # Squad: SPARK under repair (HP not full but can deploy), tired, negative trait, bond-ready pair, colonel.
    ex.soldier("SPARK-001", "Spark", 6, state="spark_repair", nick="重装步兵", in_squad=1, armor_abil=1,
               armor_gear=2, hp_gear=5)
    tired = ex.soldier(NAMES[0], "Grenadier", 6, state="tired", nick="矮子", in_squad=1,
                       upgrades=(("扩展弹匣", "ClipSizeUpgrade_Bsc"),), utils=(("FragGrenade", "破片手雷"),),
                       pcs=(("个人战斗芯片：适应 (+1 生命值)", "CommonPCSConditioning"),))
    ex.soldier(NAMES[1], "Specialist", 5, state=sq, nick="畏缩", in_squad=1, traits=(_trait("FearOfPsionics", 1),),
               pending_traits=(_pending("FearOfVipers"),), hack_gear=20)
    pa = ex.soldier(NAMES[2], "Sharpshooter", 4, state=sq, nick="'双|刃=剑'", in_squad=1,
                    perks=[dict(rank_n=5, branch=1, abil="反击", abil_t="ReturnFire", ap_cost=10, can_buy=1)],
                    rolled_perks=_rolled(4), can_rank_up=1, perk_available=1)
    pb = ex.soldier(NAMES[3], "Reaper", 4, state=sq, in_squad=1, utils=())
    col = ex.soldier(NAMES[4], "Ranger", 7, state=sq, nick="野孩子", in_squad=1,
                     upgrades=(("微力扳机", "FreeFireUpgrade_Bsc"), ("高级激光瞄准器", "CritUpgrade_Adv")),
                     pcs=(("个人战斗芯片：终极速度 (+3 移动力)", "EpicPCSSpeed"),), comint="天才",
                     comint_t="eComInt_Genius", dodge_gear=40, mob_gear=2)
    ex.cohesion(pa, pb, cohesion=30, threshold=30, compat="1.9758", compat_label="很高 (9.9)", ready=1)
    ex.bond_avail(pa, pb)
    # Barracks: 14 others; shaken, covert and injured ones cannot deploy.
    others = []
    plan = [("Templar", 5, "ready"), ("Skirmisher", 4, "ready"), ("Ranger", 3, "shaken"), ("Grenadier", 4, "shaken"),
            ("Sharpshooter", 5, "covert"), ("Specialist", 3, "covert"), ("Ranger", 5, "injured"),
            ("Specialist", 2, "injured"), ("PsiOperative", 3, "psi_training"), ("Rookie", 0, "ready"),
            ("Rookie", 0, "ready"), ("Grenadier", 2, "ready"), ("Sharpshooter", 1, "ready"), ("Ranger", 2, "tired")]
    for i, (cls, rank, state) in enumerate(plan):
        rolled = _rolled(rank) if cls in ("Ranger", "Grenadier", "Sharpshooter", "Specialist") else ()
        others.append(ex.soldier(NAMES[5 + i], cls, rank, state=state, rolled_perks=rolled))
    psi = others[8]
    ex.add("S_PSI_TRAIN", psi, abil="灵魂之火", abil_t="Soulfire", rank_n=1, branch=0, hours=112)
    ex.add("S_PSI_NEXT", psi, pos=1, abil="静滞", abil_t="Stasis", rank_n=1, branch=1, hours=120, after_training=1)
    ex.add("S_PSI_NEXT", psi, pos=2, abil="坚守", abil_t="Sustain", rank_n=4, branch=1, hours=120, after_training=1)
    ex.add("S_PSI_HIDDEN", psi, pos=4, abil="支配", abil_t="Domination", rank_n=6, branch=1, hours=168,
           after_training=1)
    ex.bond(col, others[0], level=2, compat="1.6000", compat_label="很高 (8.0)")
    ex.cohesion(tired, others[11], cohesion=12, threshold=30)
    # Missions: the selected retaliation plus a guerrilla op.
    m = ex.mission("阻止变种人的报复行动", "Terror", "MissionSource_Retaliation", region_t="WorldRegion_WestNA",
                   op="钢铁圣歌行动", difficulty="极难", expires_h=23, expiring=1, rewards=(("", "Reward_None"),),
                   sitreps=(("自动防御设备", "AutomatedDefenses", 1, "情报显示该任务区域内有大量机械敌人。"),),
                   chosen="Chosen_Warlock", chosen_pct=45, chosen_spawns=1,
                   enemies=dict(types=[("精英枪兵", "AdvStunLancerM3"), ("重型MEC", "AdvMEC_M2"), ("无面者", "Faceless")],
                                unknown=1, count=14, cached_fl=14, cached_al=4))
    ex.mission("侵入变种人列车的工作站", "HackWorkstationTrain", region_t="WorldRegion_EastAS", op="巫术漫步者行动",
               expires_h=60, rewards=(("225 补给", "Reward_Supplies"),),
               dark_event=("附带损害", "DarkEvent_CollateralDamage", "变种人步兵将会携带更多爆炸物。", "变种人步兵将会携带更多爆炸物。"),
               enemies="not_cached")
    ex.selected_mission = m["id"]
    _threats(ex, doom="6/12", chosen=[
        dict(chosen_t="Chosen_Warlock", knowledge_pct=59, encounters=2, action="训练", action_t="ChosenAction_Training",
             hunt_stage=1, appear_pct=45, missions_since=4,
             traits=(("strength", "灵能护甲", "ChosenPsionicArmor", "受到伤害减少。"), ("strength", None),
                     ("weakness", "害怕电击", "ChosenShockVulnerable", "电击伤害加倍。"))),
        "Chosen_Assassin", "Chosen_Hunter"])
    cv = ex.covert("英雄的礼遇", "CovertAction_RecruitExtraFactionSoldier", "Faction_Reapers", status="in_progress",
                   hours=101, location="西亚", reward="派系士兵", reward_details="",
                   staff=[dict(unit=others[4], reward="闪避 +7", reward_t="Reward_StatBoostDodge"),
                          dict(required=False, unit=others[5], reward="规避风险： 士兵受伤",
                               reward_t="Reward_DecreaseRisk")])
    _base(ex, psi=True, bm="open", covert_event=cv, chosen_regions={"WorldRegion_WestNA": "Chosen_Warlock"},
          at=(6, "region"), psi_trainee=psi)
    return ex


def _covert_world():
    ex = MockExport(date="2035-07-01T00:30", screen="UICovertActions")
    for i, (cls, rank) in enumerate((("Ranger", 4), ("Sharpshooter", 5), ("Grenadier", 3), ("Specialist", 4),
                                     ("Reaper", 3), ("Skirmisher", 2), ("Rookie", 0), ("Templar", 2))):
        ex.soldier(NAMES[i], cls, rank, state="tired" if i == 3 else "ready",
                   rolled_perks=_rolled(rank) if cls == "Ranger" else (),
                   pending_traits=(_pending("FearOfMecs"),) if i == 2 else ())
    ex.mission("从变种人设施处收集物品", "RecoverItemADV", region_t="WorldRegion_NorthAS", op="强力天空行动",
               expires_h=70, rewards=(("64 情报", "Reward_Intel"),), chosen="Chosen_Assassin", chosen_pct=0,
               chosen_spawns=0, enemies=dict(types=[("变种人士兵", "AdvTrooperM2")], unknown=2, count=9))
    _threats(ex, doom="3/12", fortress=0, chosen=[
        dict(chosen_t="Chosen_Assassin", knowledge_pct=52, encounters=2, action="报复行动",
             action_t="ChosenAction_Retribution", appear_pct=0, missions_since=1,
             traits=(("strength", None), ("weakness", None))),
        "Chosen_Warlock", "Chosen_Hunter"], chosen_since=0)   # The Assassin was on the last mission.
    # Both risk-removal costs are unaffordable: 15 intel and 20 supplies in stock.
    risk_cost = [dict(cost="25 情报", cost_t="Intel:25", afford=0, reward="规避风险： 士兵受伤",
                      reward_t="Reward_DecreaseRisk"),
                 dict(cost="35 补给", cost_t="Supplies:35", afford=0, reward="规避风险： 士兵被俘",
                      reward_t="Reward_DecreaseRisk")]
    ex.covert("补给突袭", "CovertAction_GatherSupplies", "Faction_Reapers", hours=240, location="西亚",
              reward="补给", reward_details="获得一批补给。", new=1,
              risks=(("CovertActionRisk_SoldierWounded", 1), ("CovertActionRisk_SoldierCaptured", 0)),
              risk_up="士兵被俘:天选者知识", risk_up_t="CovertActionRisk_SoldierCaptured:chosen", level_stale=1,
              staff=[dict(), dict(), dict(required=False, req_class_t="Reaper", reward="规避风险： 士兵受伤",
                                          reward_t="Reward_DecreaseRisk")],
              costs=risk_cost)
    ex.covert("狩猎天选者刺客：第I部分", "CovertAction_RevealChosenMovements", "Faction_Reapers", hours=288,
              objective="狩猎天选者刺客：第I部分", location="新北极地区", reward="天选者动向",
              reward_details="揭示天选者刺客的动向。", can_begin=0, risks=(("CovertActionRisk_Ambush", 2),),
              risk_up="伏击:黑暗事件", risk_up_t="CovertActionRisk_Ambush:dark_event",
              staff=[dict(min_rank=6, reward="生命值 +1", reward_t="Reward_StatBoostHP"), dict()])
    ex.covert("招募工程师", "CovertAction_RecruitEngineer", "Faction_Skirmishers", hours=168, location="东亚",
              reward="工程师", reward_details="一名工程师加入XCOM。",
              staff=[dict(), dict(required=False, type="engineer", slot_t="CovertActionEngineerStaffSlot",
                                  label="工程师")],
              risks=(("CovertActionRisk_SoldierWounded", 0),))
    ex.covert("寻找圣殿骑士", "CovertAction_FindFaction", "Faction_Templars", status="influence_required",
              req_influence="高", hours=336, location="新印度", reward="派系", reward_details="", can_begin=0)
    _base(ex, ring=False, bm="hidden", month_end_h=6, contacts="4/5", covert_started=0, intel=15,
          resources=dict(supplies=20, intel=15, monthly_supplies=180, contacts="4/5"))
    return ex


def _guerrilla_world():
    ex = MockExport(date="2035-08-20T13:40", screen="UIMission_GOps")
    for i, (cls, rank) in enumerate((("Ranger", 5), ("Sharpshooter", 4), ("Grenadier", 4), ("Specialist", 3),
                                     ("Templar", 3), ("Rookie", 0), ("Ranger", 1))):
        ex.soldier(NAMES[i], cls, rank, state="shaken" if i == 6 else "ready",
                   rolled_perks=_rolled(rank) if cls in ("Ranger", "Grenadier") else ())
    g1 = ex.mission("侵入变种人列车的工作站", "HackWorkstationTrain", region_t="WorldRegion_EastAS",
                    op="巫术漫步者行动", difficulty="极难", expires_h=26,
                    rewards=(("225 补给", "Reward_Supplies"),), chosen="Chosen_Warlock", chosen_pct=30,
                    chosen_spawns=0,
                    sitreps=(("自动防御设备", "AutomatedDefenses", 1, "情报显示该任务区域内有大量机械敌人。"),),
                    dark_event=("外星编码", "DarkEvent_AlienCypher", "这个月的情报处理费用提高了100%。", "情报处理费用提高100%。"),
                    enemies=dict(types=[("精英枪兵", "AdvStunLancerM3"), ("毒蛇怪", "Viper")], unknown=1, count=12))
    ex.mission("摧毁外星人中继器", "DestroyRelay", region_t="WorldRegion_WestAS", op="巫术老鹰行动", expires_h=26,
               rewards=[{"reward": "上校 Caleb Powell - 游侠", "reward_t": "Reward_Soldier", "unit_id": 93501,
                         "rank": "上校", "class": "游侠", "class_t": "Ranger"}],
               chosen="Chosen_Assassin", chosen_pct=30, chosen_spawns=1, sitreps="hidden",
               dark_event=("新建设", "DarkEvent_NewConstruction", "外星设施倒计时减少2 周。", "外星人设施倒计时减少2 周"),
               enemies=dict(types=[("变种人军官", "AdvCaptainM2")], unknown=2, count=8))
    ex.mission("从变种人设施处收集物品", "RecoverItemADV", region_t="WorldRegion_NorthAS", op="强力天空行动",
               expires_h=26, rewards=(("64 情报", "Reward_Intel"),), dark_event="hidden",
               sitreps=(("地区侦查", "LocationScout", 0, "我们获得了任务地点的详细情报，能够看到所有敌人的活动。"),),
               enemies="not_cached")
    ex.selected_mission = g1["id"]
    _threats(ex, doom="4/12", chosen=[
        dict(chosen_t="Chosen_Warlock", knowledge_pct=40, encounters=2, action="黑暗事件",
             action_t="ChosenAction_DarkEvent", appear_pct=30, missions_since=3, traits=(("strength", None),)),
        dict(chosen_t="Chosen_Assassin", knowledge_pct=28, encounters=1, action="报复行动",
             action_t="ChosenAction_Retribution", appear_pct=30, missions_since=5, traits=(("weakness", None),)),
        "Chosen_Hunter"])
    _base(ex, bm="needs_scan", chosen_regions={"WorldRegion_EastAS": "Chosen_Warlock",
                                               "WorldRegion_WestAS": "Chosen_Assassin"},
          levels={"WorldRegion_WestAS": "outpost", "WorldRegion_NorthAS": "contact", "WorldRegion_EastAS": "contact"})
    return ex


def _doom_world(lose_timer, ambush_safe_h=None):
    ex = MockExport(date="2035-11-12T09:00", screen="UIStrategyMap")
    for i, (cls, rank) in enumerate((("Ranger", 6), ("Sharpshooter", 6), ("Grenadier", 5), ("Specialist", 5),
                                     ("Reaper", 5), ("Skirmisher", 4), ("Templar", 4), ("PsiOperative", 5))):
        ex.soldier(NAMES[i], cls, rank, state="tired" if i == 3 else "ready",
                   rolled_perks=_rolled(rank) if i < 4 else (),
                   pending_traits=(_pending("FearOfMecs"),) if i == 0 else ())
    avatar = dict(new_facility_weeks=1, retaliation_weeks=2)
    if lose_timer:
        # The countdown pauses the Avatar timers, and the Dark Events screen hides the facility weeks.
        avatar.update(lose_timer="13d5h20m", facility_doom_h=None, fortress_doom_h=None, accelerating=1,
                      new_facility_weeks=None)
    fac = _threats(ex, doom="12/12" if lose_timer else "9/12", fortress=3 if lose_timer else 2, avatar=avatar,
                   facilities=(("WorldRegion_EastEU", 3), ("WorldRegion_SouthAF", 2),
                               ("WorldRegion_EastAS", 2 if lose_timer else 1)),
                   chosen=["Chosen_Assassin", "Chosen_Warlock", "Chosen_Hunter"])
    # East Europe and South Africa are not contacted: their facilities are locked.
    for m in fac[:2]:
        m.fields.update(can_launch="0", locked="1", launch_block="需要联络该地区")
    ex.covert("延缓化身计划", "CovertAction_RemoveDoom", "Faction_Skirmishers", hours=264, location="东亚",
              reward="化身进度 -1", reward_details="", risks=(("CovertActionRisk_SoldierCaptured", 1),),
              staff=[dict(min_rank=4), dict()])
    _base(ex, psi=True, bm="hidden", resources=dict(supplies=310, intel=140), intel=140, ambush_safe_h=ambush_safe_h,
          levels={"WorldRegion_WestAS": "outpost", "WorldRegion_EastAS": "contact", "WorldRegion_NorthAS": "contact",
                  "WorldRegion_SouthAS": "contact", "WorldRegion_EastAF": "contact"})
    return ex


def _chosen_world():
    ex = MockExport(date="2035-09-05T21:10", screen="UIStrategyMap")
    soldiers = []
    for i, (cls, rank) in enumerate((("Ranger", 6), ("Sharpshooter", 6), ("Grenadier", 5), ("Specialist", 5),
                                     ("Reaper", 4), ("Skirmisher", 6), ("Templar", 3))):
        soldiers.append(ex.soldier(NAMES[i], cls, rank, state="covert" if i in (0, 5) else "ready",
                                   rolled_perks=_rolled(rank) if i < 3 else ()))
    ex.mission("突袭天选者要塞", "ChosenStrongholdShort", "MissionSource_ChosenStronghold", op="钢铁暴雨行动",
               can_launch=0, locked=1, rewards=(("", "Reward_None"),), chosen="Chosen_Warlock", chosen_pct=100,
               chosen_spawns=1, enemies="not_cached")
    hunt2 = ex.covert("狩猎天选者术士：第II部分", "CovertAction_RevealChosenStrengths", "Faction_Skirmishers",
                      status="in_progress", hours=60, objective="狩猎天选者术士：第II部分", location="东亚",
                      reward="天选者弱点", reward_details="揭示术士的优缺点。",
                      staff=[dict(unit=soldiers[5]), dict(required=False, unit=soldiers[0])])
    ex.covert("狩猎天选者术士：第III部分", "CovertAction_RevealChosenStronghold", "Faction_Skirmishers",
              status="blocked", hours=192, location="美国东部", reward="侵入要塞", reward_details="解锁天选者要塞任务。",
              can_begin=0, risks=(("CovertActionRisk_SoldierWounded", 1),),
              staff=[dict(min_rank=6, reward="生命值 +1", reward_t="Reward_StatBoostHP"), dict(),
                     dict(required=False, req_class_t="Skirmisher", reward="规避风险： 士兵受伤",
                          reward_t="Reward_DecreaseRisk")])
    rescue = ex.covert("营救被俘士兵", "CovertAction_RescueSoldier", "Faction_Skirmishers", status="blocked",
                       hours=216, location="新北极地区", reward="营救士兵", reward_details="", can_begin=0,
                       risks=(("CovertActionRisk_Ambush", 1),), staff=[dict(min_rank=3), dict()])
    ex.covert("反击天选者活动", "CovertAction_CancelChosenActivity", "Faction_Skirmishers", status="blocked",
              hours=120, location="东亚", reward="取消天选者行动", reward_details="", can_begin=0, staff=[dict()])
    ex.mission("侵入变种人列车的工作站", "HackWorkstationTrain", region_t="WorldRegion_EastAS", op="巫术漫步者行动",
               expires_h=44, rewards=(("225 补给", "Reward_Supplies"),), chosen="Chosen_Warlock", chosen_pct=25,
               chosen_spawns=0, enemies=dict(types=[("精英枪兵", "AdvStunLancerM3")], unknown=1, count=10))
    ex.chosen("Chosen_Warlock", knowledge_pct=72, encounters=4, extracts=1, captured=1, action="报复行动",
              action_t="ChosenAction_Retribution", hunt_stage=2, appear_pct=25, missions_since=3,
              traits=(("strength", "灵能护甲", "ChosenPsionicArmor", "受到伤害减少。"),
                      ("strength", "动能护甲", "ChosenKineticPlating", "没有打中天选者的射击会生成护盾。"),
                      ("weakness", "害怕电击", "ChosenShockVulnerable", "电击伤害加倍。"), ("weakness", None)))
    ex.chosen("Chosen_Assassin", knowledge_pct=18, encounters=1, action="训练", action_t="ChosenAction_Training",
              traits=(("strength", None),))
    ex.chosen("Chosen_Hunter", known=0)
    ex.soldier("Boris Ivanov", "Specialist", 4, state="captured", captor=CHOSEN["Chosen_Warlock"][1],
               captor_t="Chosen_Warlock", captor_id=CHOSEN["Chosen_Warlock"][0], rescue_action_id=rescue["action_id"],
               pending_traits=(_pending("FearOfPsionics"),))
    _threats(ex, doom="5/12")
    _base(ex, bm="open", covert_event=hunt2, chosen_regions={"WorldRegion_EastAS": "Chosen_Warlock",
                                                             "WorldRegion_NorthAS": "Chosen_Warlock"})
    return ex


def _levers_world():
    ex = MockExport(date="2035-08-03T12:00", screen="UICovertActions")
    for i, (cls, rank) in enumerate((("Ranger", 5), ("Sharpshooter", 5), ("Grenadier", 4), ("Specialist", 4),
                                     ("Reaper", 3), ("Skirmisher", 3), ("Templar", 3), ("Rookie", 0))):
        ex.soldier(NAMES[i], cls, rank, state="injured" if i == 2 else "ready",
                   rolled_perks=_rolled(rank) if cls in ("Ranger", "Sharpshooter") else ())
    _threats(ex, doom="7/12", chosen=[
        dict(chosen_t="Chosen_Warlock", knowledge_pct=47, encounters=2, action="训练",
             action_t="ChosenAction_Training", appear_pct=20, missions_since=2, kn_scalar=0.67,
             traits=(("strength", None),)),
        dict(chosen_t="Chosen_Hunter", knowledge_pct=72, kn_level=1, encounters=3, captured=1,
             action="黑暗事件", action_t="ChosenAction_DarkEvent", appear_pct=35, missions_since=4, kn_scalar=0.67,
             traits=(("weakness", None),)),
        "Chosen_Assassin"])
    ex.covert("补给突袭", "CovertAction_GatherSupplies", "Faction_Reapers", hours=240, location="西亚",
              reward="补给", reward_details="获得一批补给。", risks=(("CovertActionRisk_Ambush", 1),),
              staff=[dict(), dict()])
    ex.covert("招募科学家", "CovertAction_RecruitScientist", "Faction_Skirmishers", hours=168, location="东亚",
              reward="科学家", reward_details="一名科学家加入XCOM。", risks=(("CovertActionRisk_SoldierWounded", 0),),
              staff=[dict(), dict(required=False)])
    ex.covert("狩猎天选者猎人：第I部分", "CovertAction_RevealChosenMovements", "Faction_Templars", hours=288,
              objective="狩猎天选者猎人：第I部分", location="新印度", reward="天选者动向",
              reward_details="揭示天选者猎人的动向。", risks=(("CovertActionRisk_SoldierCaptured", 1),),
              staff=[dict(min_rank=4), dict()])
    _base(ex, bm="hidden", ring_empty=True, covert_started=1, hand="ResCard_GuardianAngels",
          wild2="ResCard_DecoysAndDeceptions")
    return ex


def _edge_world():
    ex = MockExport(date="2035-03-04T15:20", screen="UIFacilityGrid")
    for i, (cls, rank) in enumerate((("Ranger", 1), ("Grenadier", 1), ("Rookie", 0), ("Rookie", 0), ("Rookie", 0))):
        ex.soldier(NAMES[i], cls, rank, ap=None, ap_hidden=0, pcs_slots=0, rolled_perks=_rolled(rank) if rank else (),
                   pending_traits=(_pending("FearOfVipers"),) if i == 2 else ())
    ex.add("RESOURCES", supplies=130, intel=20, alloys=0, elerium=0, elerium_cores=0, ability_points=0,
           scientists=1, engineers=1, contacts=None, monthly_supplies=None, power="8/20", modular_weapons=0)
    _inventory(ex)
    _research(ex)
    _proving_ground(ex, built=False)
    ex.add("ENGINEERING", engineering=10, tutorial_lock=1)
    _avenger(ex, ring=False, gts=False, pg=False, comms=False, engineers=1)
    _gts(ex, built=False)
    ex.add("RES_NETWORK", contacts="1/2", contact_researched=0, outpost_researched=0, month_end_h=520)
    ex.world({"WorldRegion_WestAS": "contact"}, outpost_researched=False, intel=20, free_contacts=1)
    ex.faction("Faction_Reapers", influence="低", influence_level=0, order_slots=0, next_slot_locked=1)
    ex.faction("Faction_Skirmishers", known=0)
    ex.faction("Faction_Templars", known=0)
    ex.add("R_ORDER", column="wild", slot=0, empty=1)
    ex.add("R_HAND", empty=1)
    ex.add("AVATAR", doom="1/12", meter_hidden=1, facility_doom_h=900, fortress_doom_h=400)
    for t in CHOSEN:
        ex.chosen(t, known=0)
    ex.mission("夺取补给", "SupplyLineRaidATT", "MissionSource_SupplyRaid", region_t="WorldRegion_WestAS",
               op="野火行动", difficulty="中等", expires_h=48, squad_max=4, rewards=(("40 补给", "Reward_Supplies"),),
               sitreps=(("增援", "Reinforcements", 1, "敌人可能会召唤增援。"),),
               enemies=dict(types=[("变种人士兵", "AdvTrooperM1")], unknown=2, count=6))
    ex.event("科技： 解剖变种人强袭枪兵", "science", 60)
    ex.event("空投补给", "resistance", 520)
    ex.add("RECRUIT", name="Sam Fox", will=33, comint="高于平均", comint_t="eComInt_AboveAverage")
    ex.omit("scan_sites", "black_market", "projects")
    return ex


# --- scenarios -------------------------------------------------------------------------------

def squad_select():
    """编队界面：玩家正在给报复行动编队（BEGIN 带 selected_mission）。

    局面：小队 6 人：受伤的 SPARK（生命值没满但能出击）、疲惫的榴弹兵（有 will_rec_h）、带负面特质
    “害怕灵能”的专家（另有待定特质，属剧透）、一对可以结羁绊的神枪手和死神（S_COHESION ready=1）、上校游侠。
    兵营另有 14 人：动摇 2 人、隐秘行动中 2 人、受伤 2 人（这 6 人 can_deploy=0），灵能训练中 1 人、新兵等。
    仓库有弹药、手雷、通用物品、闲置配件和芯片、尸体，还有比专家手里磁力步枪更好的电浆步枪（无限）。
    任务有影子室敌人、术士（出现几率 45%，spawns 属剧透；有已揭示和未揭示的优缺点）和情境“自动防御设备”。
    日志里先有一份任务界面的导出，最后一行是 SKIP unchanged。
    正确的工具应显示：status 的 selected_mission 是报复行动；soldier squad 返回 6 人；briefing 的
    B_MISSION 该任务 selected=1，B_UNAVAIL 列出 6 人（shaken 2、covert 2、injured 2），B_BOND 有那一对，
    B_UPGRADE / B_PCS 有闲置配件和芯片；player 视图里没有任务剩余小时、敌人数量和类型、spawns。
    """
    log = MockLog()
    log.export(_squad_world("UIMission_Retaliation", 1))
    ex = _squad_world("UISquadSelect", 2)
    log.export(ex)
    log.skip(trigger="squad_select_focus", reason="unchanged", load=1, history=ex.history)
    return log.text()


def covert_month():
    """隐秘行动界面，月末前 6 小时，反抗军议事厅没建，本月还没开始过隐秘行动。

    局面：没有进行中的隐秘行动（covert_started_this_month=0）。可选行动：补给突袭（两个风险，各有一个规避
    风险费用，情报 15、补给 20 都不够，afford=0；risk_up 说明被俘风险因天选者知识上调，level_stale=1）、
    狩猎天选者刺客第 I 部分（必需人员槽要少校，兵营没人够格，can_begin=0；伏击风险因黑暗事件上调）、
    招募工程师（有工程师槽）、寻找圣殿骑士（需要影响力）。人员槽有兵种要求（死神）和军衔要求。
    黑市还没出现（剧透 appear_h 和隐藏货物）。
    正确的工具应显示：B_COVERT 第一行 busy=none、month_end_h=6；狩猎行动 min_rank=6；
    FAC_BUILD 有议事厅；get covert_actions 能看到 CA_COST 的 afford=0、risk_up 和 level_stale。
    covert 工具：CV_WIN starts_left=1；补给突袭的 CV 行带 risk_ui=偏低；CV_POOL 的 ids 都是“名#id”；
    狩猎行动的 CV_BLOCK why=军衔:少校+（军衔名取 RULES.rank_names，没有时为 军衔:6+）。
    guerrilla 的 GU_CTX：疲惫的专家能出击，在 tired 里（tired=Tomas#1004(7d)），不在 out 里。
    刺客上一个任务刚出场（AVATAR.chosen_missions_since=0）：timeline 的 TL_CHOSEN 刺客 appear=0(距上次天选者出场0个任务，满3个后才可能出场)。
    """
    log = MockLog()
    log.export(_covert_world())
    return log.text()


def guerrilla_pick():
    """游击行动三选一：任务界面 UIMission_GOps，selected_mission 是第一个。

    局面：三个游击行动都还有 26 小时过期（剧透 expires_h），各挡一个黑暗事件：外星编码、新建设、
    一个隐藏事件（de_t=HIDDEN）。奖励分别是补给、一名上校游侠（M_REWARD 带 unit_id、rank、class、class_t）、
    情报。术士在第一个，刺客在第二个（出现几率各 30%，spawns 属剧透）；第二个任务隐藏情境（M_SITREP hidden=1）。
    黑市要扫描才开放。
    正确的工具应显示：B_MISSION 三行都有 de / de_t，隐藏事件 de_t=HIDDEN；两行有 chosen；
    player 视图没有 expires_h 和 spawns，visibility=all 时 B_CLOCK 有三条 mission_expires。
    """
    log = MockLog()
    log.export(_guerrilla_world())
    return log.text()


def doom_pressure():
    """化身进度 9/12，失败倒计时还没开始。

    局面：外星设施三座（东欧 3 格、南非 2 格、东亚 1 格），要塞 2 格。东欧和南非没联络，设施任务锁着。
    化身计时器在走（剧透 facility_doom_h / fortress_doom_h），新设施 1 周、报复 2 周。有“延缓化身计划”隐秘行动。
    一个秘密黑暗事件在准备中。RULES 给出设施计时区间等常量（指挥官难度）。刚打完一次天选者伏击任务：
    伏击保护期还剩 200 小时（RES_NETWORK.ambush_safe_h）。
    正确的工具应显示：B_DOOM doom=9/12、fortress=2、facilities=6、没有 lose_timer；锁着的 B_DOOM_SRC
    带 path（est=1）；player 视图 B_CLOCK 没有 facility_doom。
    timeline：TL_DOOM full_min=0天(9+秘密≤2+设施≤2)（秘密事件按突破 +2、设施 +2 都算在此刻；没有 full_max）；
    facility=东欧设施时 TL_HIT rm=3、full_min=34天(6+秘密≤2+设施≤2+要塞≤1+新设施≤2)（各计时推迟 672 小时）；
    visibility=all 时分别是 5天(9+秘密≤2+要塞≤1) 和 40天(…)，都带 spoiler=1。
    """
    log = MockLog()
    log.export(_doom_world(False, ambush_safe_h=200))
    return log.text()


def doom_lose_timer():
    """化身进度 12/12，失败倒计时在走。

    局面同 doom_pressure，但 AVATAR 有 lose_timer=13d5h20m 和 accelerating=1，计时器暂停，所以没有
    facility_doom_h / fortress_doom_h；黑暗事件界面这时不显示新设施周数，所以也没有 new_facility_weeks。
    导出后进了战术层（日志末尾一行 PHASE）。
    正确的工具应显示：B_DOOM 有 lose_timer 和 accelerating；visibility=all 时也没有 facility_doom；
    briefing 首行 after 是 PHASE，下一行提示导出已过时。
    timeline 的 TL_DOOM 只有 lose_timer；facility=东欧设施时 TL_HIT 为 stops_timer=1、
    resume_h=744(推迟672+宽限72)、full_min=31天(9+秘密≤2+设施≤2)：摧毁后进度 9/12，倒计时停下，
    计时器推迟 672 小时、再加宽限 72 小时（RULES.doom_grace_h）后恢复，打任务停止了加速。
    """
    log = MockLog()
    ex = _doom_world(True)
    log.export(ex)
    target = next(r for r in ex.sections["missions"]
                  if r.type == "MISSION" and r["mission_t"] == "SabotageAlienFacility" and r.get("locked") != "1")
    log.phase(mission=target)
    return log.text()


def chosen_near_level():
    """术士情报 72，月末保底 +4 会升到收藏家。

    局面：术士 knowledge_pct=72、俘虏了一名士兵（captor_id 指向术士，rescue_action_id 指向营救行动），
    狩猎进度 hunt_stage=2：第 II 部分进行中，第 III 部分被挡（另一个行动在进行），要求少校。
    天选者要塞任务锁着（M_CHOSEN 是术士，appear_pct=100）。刺客已知但情报低，猎人没遇到。
    正确的工具应显示：B_CHOSEN 术士 knowledge=72 level=哨兵 to_next=3，month_end 是 76 收藏家并写明效果，
    hunt_actions 两条，stronghold 带 locked，captured_ids 有被俘士兵；roster 不列被俘士兵。
    timeline 的 TL_CHOSEN 术士 know=72(哨兵)、me=76(收藏家)、cap1=92(收藏家)、hunt_next 两条
    （第 III 部分写成 …:8天:少校+，军衔名取 RULES.rank_names）、sh=…(锁)、hero_out=Omar#1006(执行隐秘行动中60h)。
    两名士兵在进行中的第 II 部分里（COVERT.hours=60），兵营状态和游戏一样是向上取整的 3 天；GU_CTX 和
    hero_out 的时长取行动的 60 小时，不取状态的天数。
    """
    log = MockLog()
    log.export(_chosen_world())
    return log.text()


def covert_levers():
    """隐秘行动界面：能马上改善隐秘行动的手段都在，但都还没用上。

    局面：没有进行中的隐秘行动。反抗军议事厅已建，但工程师槽空着，下拉列表里有 4 名工程师
    （R_STAFF candidates）；“重重护卫”（隐秘行动不会遭到伏击）在手牌 R_HAND 里，没放进命令槽，而
    “补给突袭”带伏击风险（risks 有伏击、ambush=1）。另有招募科学家和狩猎天选者猎人第 I 部分（要求中尉）。
    命令槽里有“兵者诡道”，所以已知天选者都带 kn_scalar=0.67。
    术士 knowledge_pct=47、kn_level=1（破坏者）；猎人 knowledge_pct=72 但 kn_level=1：本月知识涨过了
    破坏者上限，等级要到月末才变，本月俘虏等加的知识最多到哨兵上限 74；月末保底不受这个上限限制。刺客没遇到。没有伏击保护期（无 ambush_safe_h）。
    正确的工具应显示：covert 有议事厅工程师槽的手段（4 名工程师，ids 写成“名#id”，时长 ×0.667）和手牌
    “重重护卫”的手段（ids 为补给突袭，month_end_h=386 为离月末换命令卡还有几小时）；timeline 的 TL_IDLE
    有 covert=空、slots 含反抗军议事厅:1，TL_CHOSEN 两人都带 scalar=0.67，术士
    know=47(破坏者)、me=50(哨兵)（4×0.67 取整为 3）、cap1=60(哨兵)（20×0.67 取整为 13），猎人
    know=72(破坏者)、me=75(收藏家)（月末按总分定等级，连升两级）、cap1=74(哨兵)（被本月上限 74 截住）。
    """
    log = MockLog()
    log.export(_levers_world())
    return log.text()


def edge_empty():
    """开局早期：5 名士兵，没有隐秘行动，没遇到天选者，缺几段。

    局面：只联络了一个地区，试验场和游击战术学院没建（status=no_facility），没有反抗军通讯；
    化身进度条还没出现（meter_hidden=1）；三名天选者都 known=0；只认识死神。没有 RULES。
    导出缺 scan_sites、black_market 和 projects 三段（模拟取不到）。普通兵种 ap 换成 ap_hidden。
    正确的工具应显示：briefing 不报错，B_MISSING 列出 scan_sites 和 black_market；B_GTS status=no_facility；
    B_CHOSEN 三行 known=0；B_COVERT 没有。
    """
    log = MockLog()
    log.export(_edge_world())
    return log.text()


SCENARIOS = {f.__name__: f for f in (squad_select, covert_month, guerrilla_pick, doom_pressure, doom_lose_timer,
                                       chosen_near_level, covert_levers, edge_empty)}


def scenario(name: str) -> str:
    """Return the log text of a named scenario; see SCENARIOS."""
    if name not in SCENARIOS:
        raise MockError(f"没有场景 '{name}'，可选：{', '.join(SCENARIOS)}")
    return SCENARIOS[name]()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Write a synthetic Launch.log for a scenario and check it.")
    p.add_argument("scenario", nargs="?", help="scenario name, or 'all'")
    p.add_argument("--out", help="output file; with 'all', a folder that gets <scenario>.log files")
    p.add_argument("--list", action="store_true", help="list the scenarios")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.list or not a.scenario:
        for name, f in SCENARIOS.items():
            print(f"{name}: {f.__doc__.strip().splitlines()[0]}")
        return 0
    if not a.out:
        p.error("--out is required")
    names = list(SCENARIOS) if a.scenario == "all" else [a.scenario]
    errors = 0
    for name in names:
        try:
            text = scenario(name)
        except MockError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        path = Path(a.out) / f"{name}.log" if a.scenario == "all" else Path(a.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        report, n = check(text)
        errors += n
        print(f"{name}: wrote {path}; {report[-1]}")
        if n:
            print("\n".join(report))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
