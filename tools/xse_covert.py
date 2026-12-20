"""Covert action report (FORMAT.md, 隐秘行动): which covert actions to run before the month-end refresh,
in which order, and whom to send.

Only one covert action runs at a time. At the month-end refresh every faction drops all covert actions
that have not started and rolls new ones; the golden-path actions (Chosen hunt steps, find a faction)
are created once and stay. Without the Resistance Ring only one covert action can start per month.
The report gives the window, each action's duration, reward and risks, its cost slots and staff
slots with who qualifies, and what blocks the rest. It does not list combinations or pick one.

Records:
- CV_WIN: the window: now, month_end_h, the running action, free_h and starts_left (est=1), whether a
  new action can start now, ring=未建 when the Resistance Ring is not built, ambush_safe_h while the
  ambush safeguard runs (no ambush risk on any action until then).
- CV_POOL: who qualifies for staff slots, the game's own list (CA_STAFF.candidates); kinds of slot (req)
  with the same people share one line, req lists them all. Each req label is on one CV_POOL line only.
  Smallest pool first; a pool holding all of a smaller one names it in incl and lists only the others.
- CV: one line per action that can start once the slot is free.
- CV_COST: one optional cost slot of the CV above it.
- CV_SLOT: one staff slot of the CV above it; who fits is on the CV_POOL line whose req holds its req.
- CV_BLOCK: an action that cannot start: influence too low, or a required slot nobody fills.
- CV_RES: stock of the resources the cost slots use, their sum, and what is short.
- CV_LEVER: a lever the player can use now; only when it is usable (Ring engineer slot empty,
  Guardian Angels order in hand while an action carries an ambush risk).
- CV|cnt=0 when the export lists no covert action.
Soldiers and staff in lists are first-name#id (xse_report.ref); costs are the game's cost text (25 补给).
"""
import math
import re

import xse_report as xr

# Golden-path covert actions: created once, never removed at the month-end refresh.
# X2StrategyElement_DefaultCovertActions (bGoldenPath) and
# XComGameState_ResistanceFaction.CleanUpFactionCovertActions (removes only CovertActions, not GoldenPathActions).
GOLDEN_PATH = {"CovertAction_RevealChosenMovements", "CovertAction_RevealChosenStrengths",
               "CovertAction_RevealChosenStronghold", "CovertAction_FindFaction",
               "CovertAction_FindFarthestFaction"}
RISK_SHORT = {"CovertActionRisk_SoldierWounded": "受伤", "CovertActionRisk_SoldierCaptured": "被俘",
              "CovertActionRisk_Ambush": "伏击"}
LEVEL_SHORT = {"0": "低", "1": "中", "2": "高"}   # XComGameState_CovertAction.GetRiskDifficultyLabel
# Engineer in the Resistance Ring: every covert action's hours × (1 − 0.3333333), truncated, the running one too
# (X2StrategyElement_XpackStaffSlots, XComGameState_HeadquartersResistance.AddCovertActionModifier,
# XComGameState_CovertAction.ModifyRemainingTime, DefaultGameData.ini RESISTANCE_RING_COVERT_ACTION_DURATION_MODIFIER).
RING_FACTOR = 1 - 0.3333333
RING_FACILITY = "ResistanceRing"
RING_SLOT = "ResistanceRingStaffSlot"
GUARDIAN_ANGELS = "ResCard_GuardianAngels"
CAP = 3000        # Output length cap (TOOLS_DESIGN 3A); over it, CV lines drop t=.


def _short_label(label):
    """Return a staff slot label without the generic 士兵: '士兵 [中士+]' -> '中士+', '散兵 [少校+]' -> '散兵 少校+'."""
    label = (label or "").strip()
    m = re.match(r"^(.*?)\s*\[(.+)\]$", label)
    if not m:
        return label
    base, rank = m[1].strip(), m[2].strip()
    return rank if base in ("", "士兵") else f"{base} {rank}"


def _risk_name(label):
    """Return a risk display label without the leading 士兵 (士兵受伤 -> 受伤)."""
    return label[2:] if label.startswith("士兵") and len(label) > 2 else label


def _removes(reward):
    """Return the risk a Reward_DecreaseRisk text negates: '规避风险： 士兵受伤' -> '受伤'."""
    text = re.split(r"[：:]", reward or "", maxsplit=1)
    return _risk_name(text[-1].strip()) if text else None


class Covert(xr.Report):
    NAME = "covert"
    VERSION = 1

    # --- facts shared by several lines ---------------------------------------------------------------
    def net(self, key):
        """Return RES_NETWORK.key as an int, or None when the export has no such field."""
        net = self.one("RES_NETWORK")
        return xr.ints(net.use(key)) if net is not None and net.get(key) not in (None, "") else None

    def ring(self):
        """Return (built, ring staff slot fields or None)."""
        built = any(r.get("facility_t") == RING_FACILITY for r in self.recs("ROOM"))
        slot = next((s for s in self.recs("R_STAFF") if s.get("slot_t") == RING_SLOT), None)
        return built, slot

    def chosen_by_faction(self):
        return {c.get("rival_faction_t"): c for c in self.recs("CHOSEN") if c.get("known") == "1"}

    def risk_labels(self, action):
        """Return [(template, short name, level)] for the risks shown on an action."""
        temps = [p for p in action.use("risks_t").split(",") if ":" in p] if action.get("risks_t") else []
        labels = [p.split(": ")[0] for p in action.get("risks", "").split(", ") if p] if action.get("risks") else []
        if action.get("risks"):
            action.use("risks")
        out = []
        for i, part in enumerate(temps):
            t, level = part.rsplit(":", 1)
            name = RISK_SHORT.get(t) or (_risk_name(labels[i]) if i < len(labels) else t)
            out.append((t, name, LEVEL_SHORT.get(level, level)))
        return out

    # --- who fits a staff slot ---------------------------------------------------------------------------
    def candidates(self, slot):
        """Return the ids who can fill an empty slot: the game's own list (CA_STAFF.candidates, written for
        every empty slot of an action not started; a bond slot lists pairs as id+id)."""
        return [c for c in (slot.use("candidates", "") or "").split(",") if c]

    def names(self):
        if "_names" not in self._groups:
            names = {s.get("id"): s.get("name") for s, _ in self.soldiers()}
            names.update({p.get("id"): p.get("name") for p in self.recs("STAFF")})
            self._groups["_names"] = names
        return self._groups["_names"]

    def with_names(self, ids):
        """Return ids as name#id (a pair as name#id+name#id); an id without a known name stays bare."""
        names = self.names()
        return ["+".join(xr.ref(names[i], i) if names.get(i) else i for i in c.split("+")) for c in ids]

    def rank_req(self, slot):
        """Return a slot's rank requirement: 少校+ (RULES.rank_names), or 6+ without them; a class goes first."""
        n = xr.ints(slot.get("min_rank"))
        base = re.match(r"^(.*?)\s*(\[|$)", (slot.get("label") or "").strip())[1].strip()
        rank = f"{xr.rank_name(self, n) or n}+"
        return rank if base in ("", "士兵") or not slot.get("req_class_t") else f"{base} {rank}"

    def pool_lines(self, pools):
        """Return one CV_POOL line per set of people, smallest set first (first use breaks ties); req lists
        every slot kind (req) with exactly that set. A req label maps to one set (body() numbers same-label
        pools #2, #3 …). When the largest other set is a proper part of this one, incl names it by its
        first req and ids lists only the people not in it (higher rank requirements nest)."""
        merged = {}
        for req, ids in pools.items():
            merged.setdefault(frozenset(ids), (ids, []))[1].append(req.replace(",", "，"))
        sets = sorted(merged, key=len)
        out = []
        for s in sets:
            ids, reqs = merged[s]
            inner = max((t for t in sets if t < s), key=len, default=None)
            b = self.line("CV_POOL").add("req", reqs).add("ok", len(ids))
            if inner is not None:
                b.add("incl", merged[inner][1][0])
                ids = [i for i in ids if i not in inner]
            out.append(b.add("ids", self.with_names(ids)).text())
        return out

    # --- lines -------------------------------------------------------------------------------------------
    def build(self):
        out = super().build()
        if len("\n".join(out)) + 1 <= CAP:
            return out
        # Many actions (Ring built, high influence): drop t= first, then the last actions' line groups.
        out = [re.sub(r"\|t=[^|]*", "", line, count=1) if line.startswith("CV|") else line for line in out]
        first = next(i for i, line in enumerate(out) if not line.startswith("#"))
        dropped = []

        def with_notes():
            notes = [f"# t= left out of CV lines to stay under {CAP} characters; get covert_actions gives action_t"]
            if dropped:
                notes.append(f"# {len(dropped)} more actions left out to stay under {CAP} characters: "
                             f"{','.join(dropped)} (get covert_actions --id <id>)")
            return out[:first] + notes + out[first:]
        while len("\n".join(with_notes())) + 1 > CAP:
            last = max((i for i, line in enumerate(out) if line.startswith("CV|")), default=None)
            if last is None:
                break
            aid = re.search(r"\|id=([^|]*)", out[last])[1]
            dropped.insert(0, aid)
            out = [line for i, line in enumerate(out)
                   if not (i >= last and re.match(r"CV(_COST|_SLOT)?\|id=" + re.escape(aid) + r"\|", line))]
        return with_notes()

    def body(self):
        covert = self.recs("COVERT")
        if not covert:
            return [self.line("CV").add("cnt", 0).text()]
        staff, costs = {}, {}
        for s in self.recs("CA_STAFF"):
            staff.setdefault(s.get("action_id"), []).append(s)
        for c in self.recs("CA_COST"):
            costs.setdefault(c.get("action_id"), []).append(c)

        busy = next((c for c in covert if c.get("status") == "in_progress"), None)
        # blocked = another action is running. An action with req_influence (any status) goes to CV_BLOCK:
        # it cannot start even when the running one ends.
        waiting = [c for c in covert if c.get("status") in ("available", "blocked") and not c.get("req_influence")]
        pools, slot_info, blocked = {}, {}, []
        for c in waiting:
            aid = c.get("action_id")
            rows, missing = [], []
            for s in staff.get(aid, []):
                if s.get("empty") != "1":
                    continue
                ids = self.candidates(s)
                req, n = _short_label(s.get("label")) or s.get("type"), 1
                key = req
                while ids and key in pools and pools[key] != ids:   # Same label, other people: own pool.
                    n += 1
                    key = f"{req}#{n}"
                rows.append((s, key, ids))
                if s.get("required") == "1" and not ids:
                    missing.append(s)
                elif ids:
                    pools.setdefault(key, ids)
            slot_info[aid] = rows
            if missing:
                blocked.append((c, missing))
        blocked_ids = {c.get("action_id") for c, _ in blocked}
        ready = [c for c in waiting if c.get("action_id") not in blocked_ids]

        out = [self.window(busy, ready)]
        out += self.pool_lines(pools)
        chosen = self.chosen_by_faction()
        for c in ready:
            out += self.action(c, costs.get(c.get("action_id"), []), slot_info[c.get("action_id")], chosen)
        for c in covert:
            if c.get("status") == "influence_required" or (c.get("status") == "blocked" and c.get("req_influence")):
                out.append(self.line("CV_BLOCK").add("id", c.use("action_id")).add("n", c.use("action"))
                           .add("why", f"影响力:{c.use('req_influence')}" if c.get("req_influence") else "影响力").text())
        for c, missing in blocked:
            why = []
            for s in missing:
                if s.get("min_rank"):
                    why.append(f"军衔:{self.rank_req(s)}")
                elif s.get("req_class_t"):
                    why.append(f"兵种:{_short_label(s.get('label'))}")
                else:
                    why.append(f"人员:{_short_label(s.get('label')) or s.get('type')}")
            line = self.line("CV_BLOCK").add("id", c.use("action_id")).add("n", c.use("action"))
            out.append(line.add("why", why).add("ok", 0).text())
        res = self.resources(ready, costs)
        if res:
            out.append(res)
        out += self.levers(busy, ready)
        return [line for line in out if line]

    def window(self, busy, ready):
        b = self.line("CV_WIN")
        date = self.ex.begin.value("date") or ""
        b.add("now", date.split("T")[0])
        me_h = self.net("month_end_h")
        b.add("month_end_h", me_h)
        busy_h = None
        if busy:
            busy_h = xr.ints(busy.use("hours"), -1)
            b.add("busy_id", busy.use("action_id")).add("busy", busy.use("action")).add("busy_h", busy_h)
        else:
            b.add("busy", "none")
        built, _ = self.ring()
        if not built:
            b.add("ring", "未建")
        started = self.net("covert_started_this_month")
        b.add("started_this_month", started)
        if busy:
            b.add("can_start", 0)
        elif built or started == 0:
            b.add("can_start", 1)
        elif started == 1:
            b.add("can_start", 0)
        # Starts left before the refresh: each action must start before month_end_h; shortest first.
        limit = None if built else (0 if started == 1 else 1 if started == 0 else None)
        est = False
        if me_h is not None:
            t0 = max(busy_h or 0, 0)
            b.add("free_h", max(me_h - t0, 0))
            est = True
            if built or limit is not None:
                t, n = t0, 0
                for h in sorted(xr.ints(c.get("hours"), 0) for c in ready):
                    if t >= me_h:
                        break
                    n, t = n + 1, t + h
                if limit is not None:   # Without the Ring: at most one start per month (bCovertActionStartedThisMonth).
                    n = min(n, limit)
                b.add("starts_left", n)
                for c in ready:
                    c.use("hours")
        # Ambush safeguard after an ambush mission: no action is ambushed until it ends (FORMAT.md RES_NETWORK).
        b.add("ambush_safe_h", self.net("ambush_safe_h"))
        return (b.est() if est else b).text()

    def action(self, c, cost_rows, slots, chosen):
        aid = c.get("action_id")
        b = self.line("CV").add("id", c.use("action_id")).add("n", c.use("action")).add("t", c.use("action_t"))
        b.add("faction", c.use("faction")).add("d", c.use("days"))   # fac_* keys mean alien facilities
        b.add("rw", c.use("reward", None))
        risks = self.risk_labels(c)
        b.add("risk", [f"{name}:{lvl}" for _, name, lvl in risks])
        b.add("raised_by", self.raised_by(c, risks, chosen))
        if c.get("level_stale") == "1":   # The UI shows an older, lower risk level (COVERT.level_stale).
            c.use("level_stale")
            b.add("risk_ui", "偏低")
        if c.get("action_t") in GOLDEN_PATH:
            b.add("stays", 1)
        out = [b.text()]
        for k in cost_rows:
            if k.get("purchased") == "1":
                continue
            line = self.line("CV_COST").add("id", aid).add("cost", k.use("cost"))
            line.add("removes", _removes(k.use("reward", None)) if k.get("reward_t") == "Reward_DecreaseRisk"
                     else k.use("reward", None))
            line.add("afford", "0" if k.get("afford") == "0" else None)
            out.append(line.text())
        for s, key, ids in slots:
            line = self.line("CV_SLOT").add("id", aid).add("req", key)
            rw = s.use("reward", None)
            if s.get("reward_t") == "Reward_DecreaseRisk":
                line.add("removes", _removes(rw))
            else:
                line.add("personal", rw.replace(" ", "") if rw else None)
            if s.get("optional") == "1":
                line.add("opt", 1)
            if not ids:   # Who fits is on the CV_POOL line whose req holds this req; nobody fits: ok=0.
                line.add("ok", 0)
            out.append(line.text())
        return out

    def raised_by(self, c, risks, chosen):
        """Return why risks are raised (COVERT.risk_up_t), or None."""
        out = []
        for part in (c.use("risk_up_t", "") or "").split(","):
            if ":" not in part:
                continue
            t, why = part.rsplit(":", 1)
            if why == "chosen":
                ch = chosen.get(c.get("faction_t"))
                who = (ch.use("class", None) or ch.use("chosen", None)) if ch else None
                k = ch.use("knowledge_pct", None) if ch else None
                item = f"{who}(知识{k})" if who and k else (who or "天选者")
            elif why == "dark_event":
                item = f"黑暗事件:{RISK_SHORT.get(t, t)}"
            else:
                item = f"{why}:{RISK_SHORT.get(t, t)}"
            if item not in out:
                out.append(item)
        return out

    def resources(self, ready, costs):
        """Sum the open cost slots of the actions that can start and compare with stock (xse_report.resource_gap)."""
        parts = []
        for c in ready:
            for k in costs.get(c.get("action_id"), []):
                if k.get("purchased") != "1" and k.get("cost_t"):
                    parts.append(xr.cost_parts(k.get("cost_t")))
        if not parts:
            return None
        total, short = xr.resource_gap(self, parts)
        have = xr.stock(self)
        b = self.line("CV_RES")
        for t in total:
            if t in have:
                b.add(xr.RESOURCE_KEYS[t], have[t])
        b.add("cost_all", xr.amounts(total)).add("short", xr.amounts(short))
        return b.est().text()

    def levers(self, busy, ready):
        out = []
        built, slot = self.ring()
        cands = [x for x in slot.get("candidates", "").split(",") if x] if slot else []
        if built and cands and slot.get("empty") == "1" and slot.get("locked") != "1" and slot.get("ui_hidden") != "1":
            slot.use("candidates")
            b = self.line("CV_LEVER").add("kind", "ring").add("ok", len(cands))
            b.add("ids", self.with_names(cands)).add("effect", "隐秘行动时长×0.667")
            after = []
            for c in ([busy] if busy else []) + ready:
                h = int(xr.ints(c.get("hours"), 0) * RING_FACTOR)
                c.use("hours")
                after.append(f"{c.get('action_id')}:{math.ceil(h / 24)}")
            out.append(b.add("d_after", after).est().text())
        slotted = any(o.get("card_t") == GUARDIAN_ANGELS for o in self.recs("R_ORDER"))
        hand = next((h for h in self.recs("R_HAND") if h.get("card_t") == GUARDIAN_ANGELS), None)
        if hand and not slotted:
            ambush = [c.get("action_id") for c in ([busy] if busy else []) + ready if c.get("ambush") == "1"]
            if ambush:
                out.append(self.line("CV_LEVER").add("kind", "card").add("n", hand.use("card"))
                           .add("t", hand.use("card_t")).add("at", "手牌").add("when", "月末换命令卡时")
                           .add("month_end_h", self.net("month_end_h"))
                           .add("effect", "隐秘行动不会遭到伏击").add("ids", ambush).text())
        return out


def covert_text(log_path=None, visibility="player") -> str:
    """Return the covert action report over the latest export."""
    return xr.run(Covert, log_path, visibility)


if __name__ == "__main__":
    import sys
    print(covert_text(sys.argv[1] if len(sys.argv) > 1 else None,
                      sys.argv[2] if len(sys.argv) > 2 else "player"), end="")
