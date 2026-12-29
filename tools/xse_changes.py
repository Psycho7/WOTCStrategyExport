"""Report tool: what changed between two exports of the same campaign (FORMAT.md, 两份导出的变化).

Answers "the mission is over / some days passed: what is different now?". Facts only: a record that is in one
export and not in the other is reported as appeared or gone, never with a guessed cause. Unchanged things
are not listed.

The base export is the last one before the latest run of PHASE (tactical) lines, or base=seq@date.
seq restarts at 1 with every game process, so a base needs its game date too and a mismatch is an error.
Both exports come from the same log; there is no comparison across a game restart.

Records:
- CH_REFUSED: no comparison, with why (and base_ok, the earliest base that works now). Never means "no change".
- CH_NONE: both exports were compared and nothing listed here differs.
- CH_RES, CH_REG: resources; regions that gained or lost contact or a radio relay.
- CH_DOOM, CH_DOOM_SRC: Avatar Project progress, in total and by source, and its acceleration.
- CH_SOLDIER, CH_BOND: soldiers and bonds that became available.
- CH_MIS, CH_DONE, CH_DARK, CH_CHOSEN: missions, finished work, dark events, the Chosen.
- CH_ITEM: item counts, storage plus everything soldiers carry, so moving gear changes nothing.
"""
import re
from collections import Counter

import xse_query as xq
import xse_report as xr

RES = (("supplies", "supplies"), ("intel", "intel"), ("alloys", "alloys"), ("elerium", "elerium"),
       ("elerium_cores", "elerium_cores"), ("ability_points", "team_ap"), ("scientists", "scientists"),
       ("engineers", "engineers"), ("monthly_supplies", "monthly"))
DARK_AT = {"pending": "准备中", "active": "进行中"}
REGION_LEVEL = {"locked": "未解锁", "unlocked": "未联络", "contact": "已联络", "outpost": "有中继站"}
MENTAL_RANK = {"eMentalState_Ready": 0, "eMentalState_Tired": 1, "eMentalState_Shaken": 2}
# Item kinds in output order. Corpses share one line; other resource items go with the items.
ITEM_KINDS = ("weapon", "armor", "upg", "pcs", "item", "corpse")
SLOT_KIND = {"eInvSlot_PrimaryWeapon": "weapon", "eInvSlot_SecondaryWeapon": "weapon",
             "eInvSlot_HeavyWeapon": "weapon", "eInvSlot_Armor": "armor", "eInvSlot_CombatSim": "pcs"}
# Left- and off-hand parts that come with another item (thrown axe, left gauntlet): not items of their own.
ATTACHED_SLOT = "eInvSlot_TertiaryWeapon"
BASE = re.compile(r"(\d+)@(\S+)")


def _delta(a, b):
    return f"{a}→{b}({b - a:+d})"


def _split(s):
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def _nm(s):
    return (s or "").replace(",", "，")


def _tag(begin):
    """Return seq@date, how a base is named."""
    return f"{begin.value('seq')}@{begin.value('date')}"


def _begin(block):
    return xq.parse_record(block[0])


def pick_base(history, base=None):
    """Return (index of the base block, None), or (None, why) when no export can serve as the default base.

    Raises XseError when base is given but is not seq@date of an earlier export in this log.
    """
    last = len(history.blocks) - 1
    if base is None:
        i = next((i for i in range(last - 1, -1, -1) if history.phase_after[i]), None)
        return (i, None) if i is not None else (None, "这份日志里,最新导出之前没有进过战术层的记录,或进战术层之前没有导出")
    m = BASE.fullmatch(base.strip())
    if not m:
        raise xq.XseError(f"changes: base must be seq@date, such as 415@2035-11-17T19:41, not '{base}': "
                          "seq restarts at 1 with every game process, so seq alone can name the wrong export")
    i = next((i for i, b in enumerate(history.blocks) if _begin(b).value("seq") == str(int(m[1]))), None)
    if i is None:
        raise xq.XseError(f"changes: no complete export with seq={m[1]} in {history.latest.path.name}; exports from before "
                          "the last game restart cannot be compared")
    date = _begin(history.blocks[i]).value("date")
    if date != m[2]:
        raise xq.XseError(f"changes: seq={m[1]} in this log has date={date}, not {m[2]}: the base is from another "
                          "game process, or the date is wrong")
    if i == last:
        raise xq.XseError(f"changes: {_tag(_begin(history.blocks[i]))} is the latest export; nothing came after it")
    return i, None


def check_path(history, i):
    """Check the exports after block i up to the latest: return (why refused, base_ok, warning), each or None."""
    begins = [_begin(b) for b in history.blocks[i:]]
    broken = [j for j, b in enumerate(begins) if j and (b.value("rewind") == "1" or b.value("campaign_changed") == "1")]
    if broken:
        j = broken[-1]
        why = "中间换过战役" if begins[j].value("campaign_changed") == "1" else "中间读过更早的存档"
        return why, (_tag(begins[j]) if j < len(begins) - 1 else None), None
    # Loads after the base: a save load, or a load that no export shows (its kind is unknown).
    first = begins[0].value("load")
    kinds = {b.value("load"): b.value("load_kind") for b in begins[1:] if b.value("load") != first}
    skipped = xr.ints(begins[-1].value("load")) - xr.ints(first) - len(kinds)
    if "save" in kinds.values() or skipped > 0:
        return None, None, "中间读过档,可能不是同一条分支"
    return None, None, None


class Changes(xr.Report):
    """The base class reads the latest export; self.old reads the base export the same way."""

    NAME = "changes"
    VERSION = 2

    def __init__(self, log, ex, visibility="player", *, history, base=None):
        super().__init__(log, ex, visibility)
        self.history = history
        self.base_i, self.no_base = pick_base(history, base)
        self.default = base is None
        self.old = None
        if self.base_i is not None:
            self.old = xr.Report(log, xq.parse_export(history.blocks[self.base_i]), visibility)

    # --- pairs of records --------------------------------------------------------------------------
    def both(self, rtype, key):
        """Return ({key: fields} in the base, the same now) for records of rtype."""
        return tuple({r.get(key): r for r in rep.recs(rtype)} for rep in (self.old, self))

    def resources(self):
        a, b = self.old.one("RESOURCES"), self.one("RESOURCES")
        if a is None or b is None:
            return []
        line = self.line("CH_RES")
        n = 0
        for f, key in RES:
            if a.get(f) and b.get(f) and a.get(f) != b.get(f):
                line.add(key, _delta(xr.ints(a.get(f)), xr.ints(b.use(f))))
                n += 1
        for f in ("contacts", "power"):
            if a.get(f) and b.get(f) and a.get(f) != b.get(f):
                line.add(f, f"{a.get(f)}→{b.use(f)}")
                n += 1
        return [line.text()] if n else []

    def regions(self):
        """CH_REG: regions whose level changed to or from contact or outpost.

        A region that only became contactable, or no longer is, is left out: timeline lists those (TL_NET).
        """
        a, b = self.both("REGION", "region_id")
        out = []
        for i, r in b.items():
            was, now = a[i].get("level") if i in a else None, r.get("level")
            if was in REGION_LEVEL and now in REGION_LEVEL and was != now and {was, now} & {"contact", "outpost"}:
                out.append(self.line("CH_REG").add("id", i).add("reg", r.get("region"))
                           .add("level", f"{REGION_LEVEL[was]}→{REGION_LEVEL[now]}").text())
        return out

    def doom(self):
        a, b = self.old.one("AVATAR"), self.one("AVATAR")
        if a is None or b is None or a.get("meter_hidden") == "1" or b.get("meter_hidden") == "1":
            return []
        x, y = xr.frac(a.get("doom")), xr.frac(b.get("doom"))
        if x is None or y is None:
            return []
        rows, moved = [], 0
        src_a, src_b = self.both("DOOM_SOURCE", "mission_id")
        mis_a, mis_b = self.both("MISSION", "id")
        for mid in sorted(set(src_a) | set(src_b), key=xr.ints):
            p, q = (xr.ints(s[mid].get("doom")) if mid in s else 0 for s in (src_a, src_b))
            if p == q:
                continue
            moved += q - p
            r = src_b.get(mid) or src_a[mid]
            row = self.line("CH_DOOM_SRC").add("id", mid).add("source_t", r.get("source_t")).add("reg", r.get("region"))
            row.add("doom", _delta(p, q))
            # The mission itself, not only its doom icon: a facility that is new on the map, or no longer there.
            if mid not in mis_a and mid in mis_b:
                row.add("chg", "出现")
            elif mid in mis_a and mid not in mis_b:
                row.add("chg", "消失")
            rows.append(row.text())
        total = y[0] - x[0]
        lost = bool(b.get("lose_timer")), bool(a.get("lose_timer"))
        fast = b.get("accelerating") == "1", a.get("accelerating") == "1"
        if not rows and x == y and lost[0] == lost[1] and fast[0] == fast[1]:
            return []
        head = self.line("CH_DOOM")
        if rows or x != y:
            head.add("doom", f"{a.get('doom')}→{b.use('doom')}({total:+d})")
        if total != moved:
            head.add("rest", f"{total - moved:+d}")
        if lost[0] != lost[1]:
            head.add("lose_timer", f"出现 {b.use('lose_timer')}" if lost[0] else "消失")
        if fast[0] != fast[1]:
            (b if fast[0] else a).use("accelerating")
            head.add("accel", "开始" if fast[0] else "结束")
        return [head.text()] + rows

    # --- soldiers ----------------------------------------------------------------------------------
    @staticmethod
    def heal_h(s):
        """Return hours of healing left, or None when s is not healing or the timer is paused (huge numbers)."""
        if s.get("hq_status") != "eStatus_Healing" or not s.get("status_n"):
            return None
        h = xr.ints(s.get("status_n")) * (24 if s.get("status_unit") == "天" else 1)
        return h if h < 24 * 365 else None

    @staticmethod
    def hurt(s):
        return s.get("hq_status") == "eStatus_Healing" or xr.not_full(s.get("hp")) is not None

    def soldier_line(self, sid, a, b):
        """Return the CH_SOLDIER line for a soldier in one or both exports, or None when nothing listed changed."""
        s, sub = b or a
        line = self.line("CH_SOLDIER").add("id", sid).add("n", _nm(s.use("name"))).add("c", s.use("class"))
        if b is None:
            return line.add("r", s.use("rank")).add("chg", "不在名单里了").text()
        old, old_sub = a or ({}, {})
        found = a is None
        ranked = a is not None and xr.ints(s.get("rank_n")) > xr.ints(old.get("rank_n"))
        line.add("r", f"{old.get('rank')}→{s.use('rank')}" if ranked else s.use("rank"))
        if a is None:
            line.add("chg", "新加入")
        if s.get("captured") == "1":
            if old.get("captured") != "1":
                line.add("captor", s.use("captor", None) or "未知")
                found = True
            return line.text() if found or ranked else None
        if old.get("captured") == "1":
            line.add("chg", "回到兵营")
            found = True
        before, after = self.heal_h(old), self.heal_h(s)
        # Hurt again while healing: the time left went up. Days are rounded up, so a day's difference counts.
        if self.hurt(s) and (not a or not self.hurt(old) or (before is not None and after is not None and after > before)):
            line.add("status", xr.soldier_reason(self, s) if s.get("hq_status") == "eStatus_Healing" else "受伤")
            line.add("hp", s.use("hp"))
            found = True
        if MENTAL_RANK.get(s.get("mental_t"), 0) > MENTAL_RANK.get(old.get("mental_t"), 0):
            s.use("mental_t")
            line.add("m", xr.mental(s))
            found = True
        had = {t.get("trait_t") for t in old_sub.get("S_TRAIT", [])}
        traits = [_nm(t.use("trait")) for t in sub.get("S_TRAIT", [])
                  if t.get("positive") != "1" and t.get("trait_t") not in had]
        line.add("trait", traits)
        return line.text() if found or ranked or traits else None

    def soldiers_changed(self):
        # groups() keeps captured soldiers, unlike soldiers().
        a, b = ({s.get("id"): (s, sub) for s, sub in rep.groups("soldiers") if s.get("id")} for rep in (self.old, self))
        if not a and not b:
            return []
        out = [self.soldier_line(i, a.get(i), b[i]) for i in b] + [self.soldier_line(i, a[i], None)
                                                                for i in a if i not in b]
        return [x for x in out if x]

    def bonds(self):
        def ready(rep):
            names = {s.get("id"): s.get("name") for s in rep.recs("SOLDIER")}
            return {(frozenset((c.get("id"), c.get("mate_id"))), c.get("level")): (c, names)
                    for c in rep.recs("S_COHESION") if c.get("ready") == "1"}
        a, b = ready(self.old), ready(self)
        out = []
        for key, (c, names) in b.items():
            if key in a:
                continue
            c.use("ready")
            pair = [xr.ref(names.get(c.get("id")), c.use("id")), xr.ref(c.use("mate"), c.use("mate_id"))]
            out.append(self.line("CH_BOND").add("ids", pair).add("bond_to", f"L{xr.ints(c.use('level')) + 1}").text())
        return out

    # --- missions, work, threats -------------------------------------------------------------------
    def missions(self):
        a, b = self.both("MISSION", "id")
        out = []
        for rows, other, chg in ((b, a, "出现"), (a, b, "消失")):
            for mid, m in rows.items():
                if mid not in other:
                    out.append(self.line("CH_MIS").add("chg", chg).add("id", mid).add("n", m.use("mission"))
                               .add("reg", m.use("region", None)).add("source_t", m.use("source_t"))
                               .add("rw", m.use("reward", None) if chg == "出现" else None).text())
        return out

    def done(self):
        out = []

        def add(kind, names):
            if names:
                out.append(self.line("CH_DONE").add("kind", kind).add("items", [_nm(n) for n in names]).text())
        a, b = self.both("R_DONE", "tech_t")
        add("lab", [r.use("tech") for t, r in b.items()
                    if t not in a or xr.ints(r.get("times"), 1) > xr.ints(a[t].get("times"), 1)])
        # A one-time project that left the queue is done when it is not among the remaining projects either (a
        # cancelled one goes back there). Repeatable ones stay in PJ_REPEAT: done or cancelled cannot be told.
        q_a, q_b = self.both("PG_QUEUE", "tech_t")
        remain = {p.get("pj_t") for t in ("PJ", "PJ_REPEAT") for p in self.recs(t)}
        if self.recs("PJ_REPEAT"):   # An export cut short has no project list to check against.
            add("pg", [r.use("tech") for t, r in q_a.items() if t not in q_b and t not in remain])
        r_a, r_b = self.both("ROOM", "room_id")
        add("facility", [r.use("facility") for i, r in r_b.items()
                         if r.get("state") == "facility" and i in r_a and
                         (r_a[i].get("state") != "facility" or r_a[i].get("facility_t") != r.get("facility_t"))])
        c_a = {c.get("action_id"): c for c in self.old.recs("COVERT") if c.get("status") == "in_progress"}
        running = {c.get("action_id") for c in self.recs("COVERT") if c.get("status") == "in_progress"}
        if self.recs("COVERT") or "covert_actions" in self.ex.sections:
            add("covert", [c.use("action") for i, c in c_a.items() if i not in running])
        return out

    def dark(self):
        a, b = self.both("DARK_EVENT", "de_id")
        out = []
        for i in list(b) + [i for i in a if i not in b]:
            was, now = (s[i].get("list") if i in s else None for s in (a, b))
            shown = i in a and i in b and a[i].get("secret") == "1" and b[i].get("secret") != "1"
            if was == now and not shown:
                continue
            d = b.get(i) or a[i]
            line = self.line("CH_DARK").add("id", i).add("n", _nm(d.use("de"))).add("t", d.use("de_t", None))
            if was != now:
                line.add("chg", f"{DARK_AT.get(was, '无')}→{DARK_AT.get(now, '无')}")
            else:
                line.add("chg", "已揭示")
            out.append(line.text())
        return out

    def chosen(self):
        a, b = self.both("CHOSEN", "chosen_id")
        names = [n for _, n in xq.CHOSEN_LEVELS]

        def level(c):
            n = xr.ints(c.get("kn_level"), None) if c.get("kn_level") else None
            return names[n] if n is not None and 0 <= n < len(names) else None
        out = []
        for i, c in b.items():
            old = a.get(i)
            if old is None or c.get("known") != "1":
                continue
            line, found = self.line("CH_CHOSEN").add("id", i).add("n", c.get("class") or c.get("chosen")), False
            if old.get("known") != "1":
                line.add("chg", "首次遇到")
                found = True
            if c.get("defeated") == "1" and old.get("defeated") != "1":
                c.use("defeated")
                line.add("defeated", 1)
                found = True
            if level(c) and level(old) and level(c) != level(old):
                c.use("kn_level")
                line.add("know", f"{level(old)}→{level(c)}")
                found = True
            if old.get("hunt_stage") and c.get("hunt_stage") and old.get("hunt_stage") != c.get("hunt_stage"):
                line.add("hunt", f"{old.get('hunt_stage')}→{c.use('hunt_stage')}")
                found = True
            if found:
                out.append(line.text())
        return out

    # --- items -------------------------------------------------------------------------------------
    @staticmethod
    def holdings(rep):
        """Return (count by template, {template: name}, {template: kind}, infinite templates) for one export."""
        cnt, name, kind, inf = Counter(), {}, {}, set()

        def upgrades(r, n):
            names, ts = _split(r.get("upgrades")), _split(r.get("upgrades_t"))
            for k, t in enumerate(ts):
                cnt[t] += n
                kind[t] = "upg"
                if len(names) == len(ts):
                    name.setdefault(t, names[k])
        for r in rep.recs("INV"):
            t, cat = r.get("item_t"), (r.get("cat") or "").lower()
            if r.get("infinite") == "1":
                inf.add(t)
                continue
            n = xr.ints(r.get("qty"))
            cnt[t] += n
            name[t] = r.get("item")
            kind[t] = ("corpse" if t.startswith("Corpse") else
                       {"weapon": "weapon", "armor": "armor", "upgrade": "upg", "combatsim": "pcs"}.get(cat, "item"))
            upgrades(r, n)
        for r in rep.recs("S_ITEM"):
            t = r.get("item_t")
            if r.get("slot") == ATTACHED_SLOT or not r.get("item"):
                continue
            cnt[t] += 1
            name.setdefault(t, r.get("item"))
            kind.setdefault(t, SLOT_KIND.get(r.get("slot"), "item"))
            upgrades(r, 1)
        return cnt, name, kind, inf

    def items(self):
        if not self.recs("INV") or not self.old.recs("INV"):
            return []
        a, name_a, kind_a, inf_a = self.holdings(self.old)
        b, name_b, kind_b, inf_b = self.holdings(self)
        skip = inf_a | inf_b | set(xr.RESOURCE_KEYS)   # CH_RES has the resources.
        name, kind = {**name_a, **name_b}, {**kind_a, **kind_b}
        rows = {k: [] for k in ITEM_KINDS}
        for t in list(dict.fromkeys([*b, *a])):
            d = b[t] - a[t]
            if d and t not in skip:
                rows[kind[t]].append((-d, f"{_nm(name.get(t) or t)} {d:+d}"))
        return [self.line("CH_ITEM").add("kind", k).add("items", [x for _, x in sorted(v)]).text()
                for k, v in rows.items() if v]

    # --- report ------------------------------------------------------------------------------------
    def body(self):
        if self.old is None:
            return [self.line("CH_REFUSED").add("why", f"没有可比的导出:{self.no_base}").text()]
        begin = self.old.ex.begin
        how = "last export before the last tactical mission" if self.default else "as asked"
        out = [f"# base: {_tag(begin)} screen={begin.value('screen')} ({how}); now: {_tag(self.ex.begin)}"]
        why, base_ok, warning = check_path(self.history, self.base_i)
        campaigns = [next((r.value("campaign") for r in ex.head if r.type == "CAMPAIGN"), "")
                     for ex in (self.old.ex, self.ex)]
        if why is None and campaigns[0] != campaigns[1]:
            why = "不是同一个战役"
        if why:
            line = self.line("CH_REFUSED").add("why", why).add("base_ok", base_ok)
            return out + [line.text()] + ([] if base_ok else [
                "# the latest export is the first after that load: no base exists yet; ask again after the next export"])
        if warning:
            out.insert(0, f"# warning: {warning}")
        rows = (self.resources() + self.regions() + self.doom() + self.soldiers_changed() + self.bonds() + self.missions()
                + self.done() + self.dark() + self.chosen() + self.items())
        return out + (rows or ["CH_NONE"])


def changes_text(log_path=None, visibility="player", base=None) -> str:
    """Return what changed from the base export to the latest one."""
    history = xq.export_history(log_path)
    return xr.run(Changes, visibility=visibility, latest=history.latest, history=history, base=base)


if __name__ == "__main__":
    import sys
    print(changes_text(sys.argv[1] if len(sys.argv) > 1 else None, base=sys.argv[2] if len(sys.argv) > 2 else None),
          end="")
