"""Tests for tools/xse_planning.py (FORMAT.md, 规划/需求), using only the standard library.

Run with:
    uv run python -m unittest discover -s tools/tests -p "test_*.py"

Test logs are written to a temporary folder. Set XSE_PLANNING_LOGS to real Launch.log paths
(separated by os.pathsep) to also check the length cap on real exports.
"""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import xse_format as xf  # noqa: E402
import xse_query as xq  # noqa: E402
import xse_report as xr  # noqa: E402
import xse_planning as xp  # noqa: E402

V = xq.load_spec()["version"]
CAP = 3000


def u(s):
    """Escape non-ASCII text the way the exporter does (\\uXXXX)."""
    return "".join(c if ord(c) < 128 else "\\u%04X" % ord(c) for c in s)


def pj(kind, name, t, cost="", meets=1, visible=1, **extra):
    rest = "".join(f"|{k}={v}" for k, v in extra.items())
    return u(f"PJ|kind={kind}|pj={name}|pj_t={t}|visible={visible}|cost_t={cost}|meets_req={meets}{rest}")


def rep(kind, name, t, cost, meets=1, visible=1, cost_n=""):
    return u(f"PJ_REPEAT|kind={kind}|pj={name}|pj_t={t}|cost_t={cost}|meets_req={meets}|visible={visible}"
             + (f"|cost_n={cost_n}" if cost_n else ""))


PROJECTS = [
    pj("lab", "解剖看门人", "AutopsyGatekeeper", "CorpseGatekeeper:1", cost_n="看门人外壳", req_item="看门人外壳",
       req_item_t="CorpseGatekeeper", autopsy=1),
    pj("lab", "高斯武器", "GaussWeapons", "AlienAlloy:5", cost_n="外星合金"),
    pj("lab", "重型等离子", "HeavyPlasma", "EleriumCore:1", meets=0, visible=0, unmet="tech", cost_n="超铀核心",
       req_tech="高斯武器", req_tech_t="GaussWeapons"),
    pj("lab", "风暴枪", "StormGun", "EleriumCore:1", meets=0, visible=0, unmet="tech", cost_n="超铀核心",
       req_tech="重型等离子", req_tech_t="HeavyPlasma"),
    pj("lab", "板甲", "PlatedArmor2", "", meets=0, visible=0, unmet="tech", req_tech="解剖破坏者",
       req_tech_t="AutopsySectopod"),
    pj("lab", "解剖猎人", "AutopsyHunter", "", meets=0, visible=0, unmet="item", req_item="猎人尸体",
       req_item_t="CorpseChosenSniper"),
    u("PJ_ALT|pj_t=AutopsyHunter|i=1|meets=0|req_tech=高斯武器|req_tech_t=GaussWeapons"),
    pj("schematic", "等离子步枪", "AssaultRifle_BM_Schematic", "Supplies:175,AlienAlloy:15,EleriumDust:10",
       cost_n="补给,外星合金,超铀水晶"),
    pj("facility", "暗影舱", "ShadowChamber", "Supplies:225,EleriumCore:1", meets=0, unmet="objective",
       cost_n="补给,超铀核心", req_obj="破坏外星人的网络", req_obj_t="T1_M5_SKULLJACKCodex"),
    pj("upgrade", "通讯站", "ResistanceComms_AddlComm", "Supplies:100", meets=0, unmet="facility", cost_n="补给",
       req_fac="反抗军通讯", req_fac_t="ResistanceComms", fac="反抗军通讯", fac_t="ResistanceComms", fac_built=0),
    rep("item", "纳米背心", "NanofiberVest", "CorpseAdventTrooper:2,Supplies:30", cost_n="变种人士兵尸体,补给"),
    rep("pg", "幽灵护甲", "WraithSuit", "EleriumCore:1,Supplies:40,AlienAlloy:8,EleriumDust:4", meets=0, visible=0,
        cost_n="超铀核心,补给,外星合金,超铀水晶"),
]

SELL = [
    u("BM_SELL|item=外星合金|item_t=AlienAlloy|qty=56|interest=1|price=6"),
    u("BM_SELL|item=超铀水晶|item_t=EleriumDust|qty=53|price=5"),
    u("BM_SELL|item=看门人外壳|item_t=CorpseGatekeeper|qty=3|price=10"),
    u("BM_SELL|item=变种人士兵尸体|item_t=CorpseAdventTrooper|qty=11|price=3|batch=2"),
    u("BM_SELL|item=终极激光瞄准器|item_t=CritUpgrade_Sup|qty=1|price=33"),
    u("BM_SELL|item=灰人尸体|item_t=CorpseSectoid|qty=4|price_pending=1"),
]


RANKS = "新兵,二等兵,下士,中士,中尉,上尉,少校,上校"   # RULES.rank_names as the CN client names them


def export(projects=True, sell=True, bm_state="open", seq=1, rules=False):
    body = [f"BEGIN|v={V}|seq={seq}|trigger=choose_research_open|date=2035-10-02T02:17|history=1|realtime=1"
            "|load=1|load_kind=save|rewind=0|campaign_changed=0|screen=UIChooseResearch",
            "CAMPAIGN|campaign=c|difficulty=d",
            "SECTION|name=resources|count=1",
            "RESOURCES|supplies=32|monthly_supplies=258|intel=209|alloys=56|elerium=53|elerium_cores=0"
            "|ability_points=1|scientists=8|engineers=8|power=40/51|power_state=ePowerState_Yellow"
            "|modular_weapons=1|reuse_upgrades=1|reuse_pcs=0|can_cure_traits=1",
            "SECTION|name=inventory|count=4",
            u("INV|item=看门人外壳|item_t=CorpseGatekeeper|qty=3|cat=Resource|tier=0"),
            u("INV|item=变种人士兵尸体|item_t=CorpseAdventTrooper|qty=11|cat=Resource|tier=0"),
            u("INV|item=灰人尸体|item_t=CorpseSectoid|qty=4|cat=Resource|tier=0"),
            u("INV|item=终极激光瞄准器|item_t=CritUpgrade_Sup|qty=1|cat=Upgrade|tier=2"),
            "SECTION|name=research|count=1",
            "RESEARCH|science=60|shadow_chamber=0",
            u("R_PROJECT|list=labs|tech=解剖破坏者|tech_t=AutopsySectopod|paused=0|hours=60|days=3|time=3|pct=39"),
            u("R_DONE|tech=混合材料|tech_t=HybridMaterials"),
            "SECTION|name=gts|count=2",
            u("GTS_UNLOCK|unlock=死神：入侵|unlock_t=InfiltrationUnlock|cost=75|cost_t=Supplies:75|afford=0"
              "|can_buy=0|req=|classes=死神|classes_t=Reaper|summary=s"),
            u("GTS_UNLOCK|unlock=小队规模I|unlock_t=SquadSizeIUnlock|purchased=1|summary=s"),
            ]
    if projects:
        count = sum(1 for p in PROJECTS if not p.startswith("PJ_ALT|"))
        body += [f"SECTION|name=projects|count={count}"] + PROJECTS
    body += [f"SECTION|name=black_market|count={len(SELL) if sell else 0}",
             f"BLACK_MARKET|site_id=154|state={bm_state}"] + (SELL if sell else [])
    if rules:
        body += ["SECTION|name=threats|count=1", u(f"RULES|rank_names={RANKS}")]
    body.append(f"END|seq={seq}|lines={len(body) + 1}")
    return body


def log_text(*bodies):
    lines = ["Log: Log file open, 12/17/26 11:00:00", "Init: synthetic"]
    lines += [f"[0006.{i:02d}] XSE: XSE|{b}" for i, b in enumerate(bodies)]
    return "\r\n".join(lines) + "\r\n"


def records(text):
    return [l for l in text.splitlines() if not l.startswith("#")]


def find(text, prefix):
    return [l for l in records(text) if l.startswith(prefix)]


class PlanningTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="xse_planning_test_"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def log(self, *bodies):
        p = self.dir / "Launch.log"
        p.write_bytes(log_text(*bodies).encode("utf-8"))
        return str(p)

    def test_projects_match_spec(self):
        """The projects records built here follow XseExportSpec.json (the rest of the test export is partial)."""
        ex = export()
        start = next(i for i, b in enumerate(ex) if b.startswith("SECTION|name=projects"))
        block = [ex[0]] + ex[start:start + 1 + len(PROJECTS)]
        block.append(f"END|seq=1|lines={len(block) + 1}")
        out, errors = xf.Checker(xf.load_spec(xf.SPEC_PATH)).run(log_text(*block))
        self.assertEqual(errors, 0, "\n".join(out))

    def test_need_against_stock(self):
        text = xp.planning_text(log_path=self.log(*export()))
        self.assertIn("PL_SUM|cnt=10|by=lab:6,schematic:1,facility:1,upgrade:1,gts:1|repeat_cnt=2", text)
        # Supplies and intel are never summed into the need (they are spent on much more than projects).
        self.assertNotIn("PL_FLOW", text)
        self.assertNotIn("t=Supplies", text)
        need = find(text, "PL_NEED|")
        # Sorted by left (have - need), short first; repeatables are listed by name and never summed.
        self.assertEqual(need, [
            "PL_NEED|t=EleriumCore|n=超铀核心|need=3|have=0|left=-3|by=lab:2,facility:1|rep=幽灵护甲|est=1",
            "PL_NEED|t=CorpseGatekeeper|n=看门人外壳|need=1|have=3|left=2|by=lab:1|price=10|est=1",
            "PL_NEED|t=AlienAlloy|n=外星合金|need=20|have=56|left=36|by=lab:5,schematic:15|price=6|rep=幽灵护甲|est=1",
            "PL_NEED|t=EleriumDust|n=超铀水晶|need=10|have=53|left=43|by=schematic:10|price=5|rep=幽灵护甲|est=1",
        ])

    def test_sell(self):
        path = self.log(*export())
        text = xp.planning_text(log_path=path)
        # The summary has lines only for what a listed project costs or requires; the trooper corpse
        # (needed by no project) and the scope are only counted: cnt and val cover them all.
        self.assertEqual(find(text, "PL_SELL|"), [
            "PL_SELL|t=AlienAlloy|n=外星合金|sell=36|basis=已列项目|price=6|rep=幽灵护甲|est=1",
            "PL_SELL|t=EleriumDust|n=超铀水晶|sell=43|basis=已列项目|price=5|rep=幽灵护甲|est=1",
            "PL_SELL|t=CorpseGatekeeper|n=看门人外壳|sell=2|basis=已列项目|price=10|req_by=解剖看门人|est=1",
            "PL_SELL|kind=sum|cnt=4|val=467|basis=已列项目|est=1",
            "PL_SELL|kind=other|cnt=1|val=33|est=1",
            "PL_SELL|kind=unpriced|items=灰人尸体x4",
        ])
        self.assertIn("\n# PL_SELL lists only what a listed project costs or requires; planning kind=sell", text)
        # kind=sell lists every item.
        text = xp.planning_text(log_path=path, kind="sell")
        self.assertNotIn("# PL_SELL", text)
        self.assertEqual(find(text, "PL_PJ|") + find(text, "PL_NEED|"), [])
        sell = find(text, "PL_SELL|")
        self.assertEqual(sell, [
            "PL_SELL|t=AlienAlloy|n=外星合金|sell=36|basis=已列项目|price=6|rep=幽灵护甲|est=1",
            "PL_SELL|t=EleriumDust|n=超铀水晶|sell=43|basis=已列项目|price=5|rep=幽灵护甲|est=1",
            "PL_SELL|t=CorpseGatekeeper|n=看门人外壳|sell=2|basis=已列项目|price=10|req_by=解剖看门人|est=1",
            "PL_SELL|t=CorpseAdventTrooper|n=变种人士兵尸体|sell=11|basis=已列项目|price=3|batch=2|rep=纳米背心|est=1",
            # 36*6 + 43*5 + 2*10 + 11*3//2 = 216 + 215 + 20 + 16
            "PL_SELL|kind=sum|val=467|basis=已列项目|est=1",
            "PL_SELL|kind=other|items=终极激光瞄准器x1(33 补给)",
            "PL_SELL|kind=unpriced|items=灰人尸体x4",
        ])

    def test_block(self):
        block = find(xp.planning_text(log_path=self.log(*export())), "PL_BLOCK|")
        self.assertEqual(block, [
            # Storm gun waits on heavy plasma, which waits on gauss: the next startable step is gauss.
            # The ripper autopsy is in progress, so it is in wait (as PL_PJ), not next.
            "PL_BLOCK|why=tech|cnt=3|next=高斯武器:2|wait=解剖破坏者:1|est=1",
            "PL_BLOCK|why=item|cnt=1|req=猎人尸体:1",
            "PL_BLOCK|why=facility|cnt=1|req=反抗军通讯:1",
            "PL_BLOCK|why=objective|cnt=1|req=破坏外星人的网络:1",
            "PL_BLOCK|why=cost|cnt=1|by=补给:1|est=1",
        ])

    def test_kind_lab(self):
        text = xp.planning_text(log_path=self.log(*export()), kind="lab")
        self.assertEqual(records(text), [
            "PL_PJ|t=AutopsyGatekeeper|n=解剖看门人|cost=1 看门人外壳|autopsy=1",
            "PL_PJ|t=GaussWeapons|n=高斯武器|cost=5 外星合金",
            "PL_PJ|t=HeavyPlasma|n=重型等离子|cost=1 超铀核心|short=1 超铀核心|unmet=tech|req=高斯武器"
            "|next=高斯武器|steps=1|visible=0|est=1",
            "PL_PJ|t=StormGun|n=风暴枪|cost=1 超铀核心|short=1 超铀核心|unmet=tech|req=重型等离子"
            "|next=高斯武器|steps=2|visible=0|est=1",
            "PL_PJ|t=PlatedArmor2|n=板甲|unmet=tech|req=解剖破坏者|wait=解剖破坏者|steps=1|visible=0|est=1",
            "PL_PJ|t=AutopsyHunter|n=解剖猎人|unmet=item|req=猎人尸体|visible=0",
            "PL_ALT|t=AutopsyHunter|i=1|tech=高斯武器|meets=0",
        ])
        self.assertNotIn("# not shown in the game UI", text)   # reports name no uiHidden fields

    def test_kind_upgrade_repeat_gts(self):
        path = self.log(*export())
        self.assertEqual(records(xp.planning_text(log_path=path, kind="upgrade")), [
            "PL_PJ|t=ResistanceComms_AddlComm|n=通讯站|cost=100 补给|short=68 补给|unmet=facility"
            "|req=反抗军通讯|facility=反抗军通讯|facility_built=0|est=1"])
        self.assertEqual(records(xp.planning_text(log_path=path, kind="repeat")), [
            "PL_REPEAT|kind=item|t=NanofiberVest|n=纳米背心|cost=2 变种人士兵尸体,30 补给",
            "PL_REPEAT|kind=pg|t=WraithSuit|n=幽灵护甲|cost=1 超铀核心,40 补给,8 外星合金,4 超铀水晶"
            "|short=1 超铀核心,8 补给|meets_req=0|visible=0|est=1"])
        self.assertEqual(records(xp.planning_text(log_path=path, kind="gts")), [
            "PL_PJ|t=InfiltrationUnlock|n=死神：入侵|cost=75 补给|short=43 补给|c=死神|est=1"])
        pg = xp.planning_text(log_path=path, kind="pg")
        self.assertEqual(records(pg), ["PL_PJ|kind=pg|cnt=0"])
        # The repeatable Proving Ground project is named, pointing to kind=repeat.
        self.assertIn("# repeatable projects of this kind are listed by planning kind=repeat (1): 幽灵护甲", pg)
        self.assertNotIn("kind=repeat", xp.planning_text(log_path=path, kind="lab"))

    def test_item_quantity_blocker(self):
        """A held-quantity requirement not met is written as have/need with the item name, like a cost."""
        extra = pj("lab", "解剖", "AutopsyX", "", meets=0, unmet="item", req_qty_t="CorpseGatekeeper:5")
        PROJECTS.append(extra)
        self.addCleanup(PROJECTS.remove, extra)
        block = find(xp.planning_text(log_path=self.log(*export())), "PL_BLOCK|why=item")
        self.assertEqual(block, ["PL_BLOCK|why=item|cnt=2|req=猎人尸体:1,3/5 看门人外壳:1"])

    def test_special_and_rank(self):
        """A special requirement lists its function and the blocked projects; a rank uses RULES.rank_names."""
        extra = [pj("pg", "终极项目", "FinalProject", "", meets=0, visible=0, unmet="special", special=1,
                    special_fn="IsFacilityMissionAvailable"),
                 pj("schematic", "某图纸", "SomeSchematic", "", meets=0, unmet="rank", req_rank=6)]
        PROJECTS.extend(extra)
        self.addCleanup(lambda: [PROJECTS.remove(e) for e in extra])
        block = find(xp.planning_text(log_path=self.log(*export(rules=True))), "PL_BLOCK|why=")
        self.assertIn("PL_BLOCK|why=rank|cnt=1|req=军衔少校:1", block)
        self.assertIn("PL_BLOCK|why=special|cnt=1|req=IsFacilityMissionAvailable:1|projects=终极项目", block)
        # Without RULES the rank is written as its number.
        block = find(xp.planning_text(log_path=self.log(*export())), "PL_BLOCK|why=rank")
        self.assertEqual(block, ["PL_BLOCK|why=rank|cnt=1|req=军衔6:1"])

    def test_no_template_names(self):
        """Without the export's name lists, values say NO_NAME and never show a template name."""
        extra = pj("lab", "解剖", "AutopsyX", "CorpseX:1", meets=0, unmet="tech,item,objective",
                   req_tech_t="TechX", req_item_t="CorpseX", req_obj_t="ObjX")
        PROJECTS.append(extra)
        self.addCleanup(PROJECTS.remove, extra)
        lines = records(xp.planning_text(log_path=self.log(*export()), kind="lab"))
        row = next(l for l in lines if l.startswith("PL_PJ|t=AutopsyX|"))
        self.assertEqual(row, f"PL_PJ|t=AutopsyX|n=解剖|cost=1 {xp.NO_NAME}|short=1 {xp.NO_NAME}"
                              f"|unmet=tech,item,objective|req={xp.NO_NAME}|next={xp.NO_NAME}|steps=1|est=1")
        text = xp.planning_text(log_path=self.log(*export()))
        for t in ("TechX", "CorpseX", "ObjX"):
            self.assertNotIn(f"={t}", text.replace("t=CorpseX", ""))

    def test_short_keys(self):
        """Every key the report writes is a shared short key (xse_report.SHORT_KEYS)."""
        path = self.log(*export())
        keys = set()
        for kind in (None,) + xp.KINDS:
            text = xp.planning_text(log_path=path, kind=kind)
            keys |= {p.split("=", 1)[0] for line in records(text) for p in line.split("|")[1:]}
        keys |= {p.split("=", 1)[0] for line in records(xp.planning_text(log_path=self.log(*export(sell=False))))
                 for p in line.split("|")[1:]}
        self.assertLessEqual(keys, set(xr.SHORT_KEYS))

    def test_bad_kind(self):
        with self.assertRaises(xq.XseError):
            xp.planning_text(log_path=self.log(*export()), kind="armor")

    def test_projects_missing(self):
        """Every export writes the projects section; without it the export is cut short: one error line only."""
        for kind in (None, "lab", "gts"):
            text = xp.planning_text(log_path=self.log(*export(projects=False)), kind=kind)
            self.assertIn("# error: this export has no projects section", text)
            self.assertEqual(records(text), [])

    def test_no_black_market(self):
        text = xp.planning_text(log_path=self.log(*export(sell=False, bm_state="hidden")))
        self.assertIn("PL_SELL|bm=hidden", text)
        self.assertNotIn("price=", text)
        self.assertNotIn("# PL_SELL", text)   # nothing folded
        self.assertIn("PL_SELL|bm=hidden", xp.planning_text(log_path=self.log(*export(sell=False, bm_state="hidden")),
                                                            kind="sell"))

    def test_visibility_all_same(self):
        path = self.log(*export())
        player = records(xp.planning_text(log_path=path))
        everything = records(xp.planning_text(log_path=path, visibility="all"))
        self.assertEqual(player, everything)   # no spoilers in this report

    def test_real_logs_cap(self):
        paths = [p for p in os.environ.get("XSE_PLANNING_LOGS", "").split(os.pathsep) if p]
        if not paths:
            self.skipTest("set XSE_PLANNING_LOGS to check the length cap on real exports")
        for p in paths:
            for kind in (None,) + xp.KINDS:
                with self.subTest(log=p, kind=kind):
                    # The summary stays under the cap; a kind list may be longer (FORMAT.md, 报告工具).
                    self.assertLessEqual(len(xp.planning_text(log_path=p, kind=kind)), CAP if kind is None else CAP + 500)


if __name__ == "__main__":
    unittest.main()
