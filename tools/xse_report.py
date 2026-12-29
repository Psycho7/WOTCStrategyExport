"""Shared base for the report tools (sortie, timeline, covert, guerrilla, planning, changes).

Each report answers one planning question (TOOLS_DESIGN: one tool per question).
Output rules shared by every report (FORMAT.md, 报告工具):
- The first line names the tool, its output version and the export it came from; a second
  "# after:" line says what the log shows after the export (SKIP / PHASE / none).
- Lines are RECORD|key=value|..., with short keys shared by all reports (SHORT_KEYS).
- A field with no value is left out. Lists are comma-separated in one key.
- Values computed by game rules rather than read from the export carry est=1.
- Values that use spoilers carry spoiler=1, and the last line names the spoiler fields that were read.
  Fields not shown in the game UI are not named.
- Records are read only through xse_query.Visible, so visibility="player" can never see a spoiler.
"""
from datetime import datetime

import xse_query as xq

# Short keys used by every report. The same meaning always uses the same key (FORMAT.md, 报告工具).
# Soldier references in lists are name#id with the first word of the name (ref()); the full name is only on
# the soldier's own line (n=). Amounts of resources and items are written as the game's cost text,
# "25 情报", lists "150 补给,10 外星合金" (amounts()); item counts in storage are name x count.
SHORT_KEYS = {
    # common
    "id": "id of the main object (soldier, mission, covert action, chosen …); other ids use *_id",
    "n": "display name",
    "t": "template name (only on the main entry)",
    "kind": "which kind of line, item group or project",
    "cnt": "count",
    "ids": "list of ids (name#id when the line gives names)",
    "i": "index of an alternative requirement set",
    "h": "hours from now",
    "d": "days, rounded up as in the UI",
    "by": "breakdown of a count or amount, group:value",
    "items": "list of items, name x count (changes: name +gained or -lost, or the names of what was finished)",
    "est": "1 when the line holds values computed by game rules",
    "spoiler": "1 when the line uses spoilers",
    # soldiers
    "r": "rank",
    "c": "soldier class",
    "ci": "combat intelligence",
    "m": "mental state when not Ready (疲惫 / 动摇)",
    "hp": "current/max HP, only when not full",
    "will": "current/max will",
    "kills": "kills as the soldier panel shows them, (晋升a/b) = kills counted for promotion (with assists, "
             "covert action kills …) and the number the next rank needs; no (…) at the highest rank",
    "aim": "aim",
    "psi": "psi offense",
    "abil": "learned abilities (display names)",
    "trait": "negative traits (display names)",
    "ap": "personal ability points",
    "bond": "current bond partner name#id and level",
    "bond_ready": "soldiers this one can bond with now",
    "status": "soldier status text with its days (受伤11d) when not simply available",
    "can_deploy": "0 when the soldier cannot deploy",
    "deploy": "soldiers who can deploy, with how many of them are tired: 4(疲惫1)",
    "out": "main-force soldiers who cannot deploy, name#id(reason)",
    "tired": "main-force soldiers who can deploy but are tired, name#id(time to recover)",
    "back": "soldiers who come back at that time, name#id",
    "captured": "soldiers captured by this Chosen, name#id",
    "hero_ok": "soldiers of the rival faction's hero class who can deploy, name#id, (疲惫) when tired",
    "hero_out": "soldiers of the rival faction's hero class who cannot deploy, name#id(reason)",
    "hero": "未招募 = no soldier of the rival faction's hero class in the barracks",
    "pri": "primary weapon",
    "sec": "secondary weapon",
    "armor": "armor",
    "heavy": "heavy weapon",
    "gren": "grenade slot",
    "ammo": "ammo slot",
    "util": "utility items, used/slots",
    "pcs": "combat chips, used/slots",
    # missions
    "reg": "region",
    "source_t": "mission source template name (tells what failing or ignoring the mission costs)",
    "rw": "reward",
    "diff": "mission difficulty",
    "max": "squad size",
    "exp": "1 when the mission is marked as expiring",
    "exp_h": "hours until the mission expires (spoiler)",
    "rank_limit": "highest rank allowed on the mission",
    "sitrep": "negative sitreps, name:effect, separated by ';' (隐藏 = the mission hides its sitreps)",
    "can_launch": "0 when the mission cannot be launched",
    "launch_block": "why the mission cannot be launched",
    "path": "cheapest chain of regions to contact, with intel costs",
    "types": "enemy types, display name/template name (未知 = not seen yet)",
    "unknown": "number of enemy types not yet seen",
    "cache": "why the enemy list is not available (M_ENEMIES.status: not_cached …)",
    "de": "dark event blocked by the mission",
    "same_class": "soldiers of the reward unit's class in the barracks",
    "chosen": "the Chosen on the mission (display name)",
    "appear": "chance in percent that the Chosen appears, by the game's rule; with the reason when it is 0 "
              "because too few missions passed since any Chosen appeared (RULES.chosen_gap)",
    "spawns": "1 when the game already rolled the Chosen to appear (spoiler)",
    # Chosen
    "know": "Chosen knowledge (with its level)",
    "str": "Chosen strengths; name:effect separated by ';' when the Chosen may appear, else names only",
    "weak": "Chosen weaknesses, written like str",
    "me": "Chosen knowledge after the month-end gain",
    "cap1": "Chosen knowledge after one more captured soldier",
    "scalar": "multiplier on the Chosen's knowledge gains (CHOSEN.kn_scalar)",
    "act": "the Chosen's current action",
    "counter": "whether the Chosen action can be countered (可挡 / 挡不了), with the counter action ids",
    "hunt": "Chosen hunt stage, n/RULES.hunt_steps",
    "hunt_next": "next hunt covert actions, id:days:rank+ (rank name from RULES.rank_names, else 军衔N)",
    "sh": "stronghold mission id(state)",
    # Avatar Project
    "doom": "Avatar Project progress, current/max",
    "meter_hidden": "1 when the Avatar meter is hidden in the UI",
    "lose_timer": "hours left on the lose countdown",
    "fort": "Avatar progress held by the fortress",
    "fac_n": "number of alien facilities",
    "new_fac_w": "weeks until a new alien facility",
    "ret_w": "weeks until the next retaliation",
    "full_min": "earliest time the Avatar meter can fill, with what fills it: now+source amounts (≤ = worst case)",
    "rm": "Avatar progress removed by destroying the facility",
    "stops_timer": "1 when destroying the facility ends the lose countdown, 0 when the meter stays full",
    "resume_h": "earliest hours until the paused Avatar timers tick again after the countdown ends (delay+grace)",
    "accel": "1 while the Avatar timers are accelerated (a mission expired); 开始 or 结束 in changes",
    "promo": "soldiers whose promotion or perk choice waits, name#id",
    "bond_up": "pairs that can form or raise a bond now, name#id+name#id(new level)",
    "who": "the soldier in training, name#id",
    "cards": "empty resistance order slots while cards are in hand (filled only in the month-end report)",
    "locked_n": "number of locked missions",
    "contact": "regions that can be contacted now, name(cost, scan days, 买不起 when not affordable)",
    "here": "where the Avenger is; with the scan mode at a faction HQ",
    "sites": "other scan sites, name#id(what one scan gives, hours of one scan); 黑市 with 开放 / 关闭",
    "sabotage": "1 when the Sabotage order is in a slot (-1 Avatar progress at each month end)",
    "fac_h": "hours until the next facility Avatar tick (spoiler)",
    "fort_h": "hours until the next fortress Avatar tick (spoiler)",
    "de_doom": "pending dark events counted into full_min (breakthroughs, New Construction, secret ones)",
    "locked": "1 when the mission is locked until its region is contacted",
    # idle (timeline)
    "lab": "空 when no lab research runs",
    "pg": "空 when the Proving Ground queue is empty",
    "covert": "空 when no covert action runs",
    "eng": "idle engineers who can be assigned",
    "slots": "empty staff slots someone can fill now, place:count",
    # Chosen state
    "known": "0 for a Chosen not met yet",
    "defeated": "1 for a defeated Chosen",
    # resources (stock)
    "supplies": "supplies in stock",
    "intel": "intel in stock",
    "alloys": "alien alloys in stock",
    "elerium": "elerium crystals in stock",
    "elerium_cores": "elerium cores in stock",
    "monthly": "monthly supply income",
    # covert actions
    "now": "export date",
    "month_end_h": "hours until the month-end refresh",
    "busy": "the covert action now running (none when idle)",
    "busy_id": "id of the covert action now running",
    "busy_h": "hours left on the covert action now running",
    "ring": "未建 when the Resistance Ring is not built",
    "started_this_month": "1 when a covert action already started this month",
    "can_start": "1 when a covert action can start now",
    "free_h": "hours from the end of the running action to the month-end refresh",
    "starts_left": "most covert actions that can still start before the refresh",
    "ambush_safe_h": "hours left on the ambush safeguard",
    "faction": "resistance faction (display name)",
    "risk": "risks, name:level",
    "raised_by": "why risks are raised",
    "risk_ui": "偏低 when the UI shows an older risk level, lower than the game's real chance",
    "stays": "1 when the action is not removed at the month-end refresh",
    "removes": "risk removed by filling the slot",
    "personal": "reward to the unit in the slot",
    "opt": "1 for an optional slot",
    "ok": "how many fit (0 = nobody)",
    "incl": "a CV_POOL req whose people are all in this pool too; ids then lists only the others",
    "req": "requirement: staff slot label, or what a project is blocked on",
    "why": "why something cannot start: what is unmet",
    "afford": "0 when the stock does not cover the cost",
    "cost_all": "sum of the costs, amounts",
    "effect": "what the lever does",
    "d_after": "days of each action after the lever, id:days",
    "at": "where the card is now",
    "when": "when the lever can be used",
    # costs and projects
    "cost": "cost, amounts (25 情报,10 外星合金)",
    "short": "amounts missing from the stock",
    "need": "amount all remaining one-time projects need",
    "have": "amount in stock",
    "left": "stock minus need (negative = short)",
    "price": "black market price per unit, supplies",
    "batch": "units per price at the black market",
    "sell": "units left over after the need",
    "val": "total value, supplies",
    "rep": "repeatable projects that also use it",
    "req_by": "projects that require holding the item",
    "bm": "black market state when it has no sale list",
    "repeat_cnt": "number of repeatable projects (never summed into the need)",
    "basis": "what a computed amount accounts for (已列项目: only the remaining one-time projects listed)",
    "projects": "projects on this line (display names)",
    "unmet": "requirement categories not met",
    "meets_req": "0 when the requirements are not met",
    "meets": "1 when this alternative requirement set is met",
    "next": "research projects that can start now on the prerequisite chain",
    "wait": "research projects in progress on the prerequisite chain",
    "steps": "research projects left on the longest prerequisite chain",
    "tech": "required research",
    "item": "required items",
    "facility": "Avenger facility of the upgrade",
    "facility_built": "0 when that facility is not built",
    "autopsy": "1 for an autopsy",
    "inspired": "1 when the research is inspired",
    "visible": "0 when the game's list does not show it now",
    "free": "1 when the facility is free after this event",
    # changes: a value that changed is written before→after, amounts with the difference: 308→559(+251)
    "chg": "what happened between the two exports: 出现 / 消失 / 新加入 / 不在名单里了 …, dark events 准备中→进行中",
    "rest": "change of the Avatar Project total that the listed sources do not account for",
    "team_ap": "shared ability points",
    "scientists": "number of scientists",
    "engineers": "number of engineers",
    "contacts": "resistance contacts, used/capacity",
    "level": "a region's contact and radio relay, before→now",
    "power": "Avenger power, used/capacity",
    "captor": "who captured the soldier",
    "bond_to": "bond level the pair can now form or reach",
    "base_ok": "earliest export that can serve as the base, seq@date",
}


class Line(xq._BLine):
    """One report record. Empty values are skipped, and spoiler=1 is added when a spoiler was read."""

    def est(self):
        self.vis.est_used = True
        return self.add("est", 1)


class Report:
    """Base class for one report over the latest export.

    Subclasses set NAME and VERSION and implement body() -> list[str].
    """

    NAME = "report"
    VERSION = 1

    def __init__(self, log, ex, visibility="player"):
        if visibility not in ("player", "all"):
            raise xq.XseError(f"{self.NAME}: visibility must be player or all, not '{visibility}'")
        self.log, self.ex = log, ex
        self.vis = xq.Visible(ex, visibility)
        self.all = visibility == "all"
        self.by_type = {}
        for _, recs in ex.sections.values():
            for r in recs:
                f = self.vis.fields(r)
                if f is not None:
                    self.by_type.setdefault(r.type, []).append(f)
        self._groups = {}

    # --- reading -------------------------------------------------------------------------------
    def recs(self, rtype):
        """Return visible field dicts for every record of rtype, in export order."""
        return self.by_type.get(rtype, [])

    def one(self, rtype):
        rows = self.recs(rtype)
        return rows[0] if rows else None

    def groups(self, section):
        """Return [(main_fields, {sub_type: [sub_fields]})] for a section, visible records only."""
        if section not in self._groups:
            out = []
            if section in self.ex.sections:
                for main, kids in xq.group_section(self.ex.sections[section][1], self.ex.spec):
                    m = self.vis.fields(main)
                    if m is None:
                        continue
                    sub = {}
                    for k in kids:
                        kf = self.vis.fields(k)
                        if kf is not None:
                            sub.setdefault(k.type, []).append(kf)
                    out.append((m, sub))
            self._groups[section] = out
        return self._groups[section]

    def soldiers(self):
        """Return [(SOLDIER fields, subs)] for barracks soldiers in roster order (captured excluded)."""
        if "_soldiers" not in self._groups:
            out = []
            for main, kids in xq.roster_order(xq.soldier_groups(self.ex), self.vis):
                s = self.vis.fields(main)
                sub = {}
                for k in kids:
                    kf = self.vis.fields(k)
                    if kf is not None:
                        sub.setdefault(k.type, []).append(kf)
                out.append((s, sub))
            self._groups["_soldiers"] = out
        return self._groups["_soldiers"]

    def line(self, rtype):
        return Line(self.vis, rtype)

    # --- header and footer ---------------------------------------------------------------------
    def header(self):
        ex, log = self.ex, self.log
        head = (f"# {self.NAME} v={self.VERSION} | export seq={ex.begin.value('seq')} v={ex.begin.value('v')} "
                f"date={ex.begin.value('date')} screen={ex.begin.value('screen')}")
        if ex.begin.get("selected_mission") is not None:
            head += f" selected_mission={ex.begin.value('selected_mission')}"
        if log.exported:
            head += f" | exported {log.exported:%Y-%m-%d %H:%M} ({xq._ago(log.exported, datetime.now())})"
        out = [log.note] if log.note else []
        out.append(head + f" | visibility={'all' if self.all else 'player'}")
        if log.after:
            last = xq.parse_record(log.after[-1])
            out.append("# after: " + (f"PHASE (tactical) seq={last.value('seq')}: this export is out of date"
                                      if last.type == "PHASE" else f"SKIP {last.value('reason')}"))
        else:
            out.append("# after: none")
        if log.open_block:
            out.append("# warning: an export has started but not finished; ask again in a moment")
        return out

    def footer(self):
        est = (["# est=1: computed by the game's rules"]
               if getattr(self.vis, "est_used", False) else [])
        return est + xq._footer(self.vis.marks, hidden=False)

    def body(self):
        raise NotImplementedError

    def build(self):
        body = self.body()
        return self.header() + body + self.footer()


def run(cls, log_path=None, visibility="player", latest=None, **kwargs) -> str:
    """Build report cls over the latest export and return its text. Pass latest if it is already loaded."""
    log = latest or xq.latest_export(log_path)
    ex = xq.parse_export(log.block)
    return "\n".join(cls(log, ex, visibility, **kwargs).build()) + "\n"


# --- shared computations (one rule, computed once; TOOLS_DESIGN 原则) ---------------------------

def ints(s, default=0):
    return xq._int(s, default)


def frac(s):
    """Return (current, max) for a 'a/b' value, or None."""
    if not s or "/" not in str(s):
        return None
    a, b = str(s).split("/", 1)
    try:
        return int(a), int(b)
    except ValueError:
        return None


def not_full(s):
    """Return s when it is 'a/b' with a < b, else None (HP and will are shown only when not full)."""
    v = frac(s)
    return s if v and v[0] < v[1] else None


MENTAL_SHORT = {"eMentalState_Tired": "疲惫", "eMentalState_Shaken": "动摇"}


def mental(s):
    """Return 疲惫 / 动摇 for a soldier that is not Ready, else None."""
    return MENTAL_SHORT.get(s.get("mental_t"))


STATUS_UNIT = {"天": "d", "小时": "h"}


def covert_hours(rep):
    """Return {soldier id: hours left} for soldiers in a slot (CA_STAFF.unit_id) of the running covert action.

    The hours are COVERT.hours; the barracks status shows the same time as days rounded up
    (XComGameState_Unit.GetStatusStringsSeparate).
    """
    if "_covert_hours" not in rep._groups:
        running = {c.get("action_id"): c for c in rep.recs("COVERT")
                   if c.get("status") == "in_progress" and ints(c.get("hours"), -1) >= 0}
        rep._groups["_covert_hours"] = {st.get("unit_id"): running[st.get("action_id")]
                                        for st in rep.recs("CA_STAFF")
                                        if st.get("unit_id") and st.get("action_id") in running}
    return {uid: ints(c.use("hours")) for uid, c in rep._groups["_covert_hours"].items()}


def soldier_reason(rep, s):
    """Return why a soldier is listed: the barracks status with its time, plus 疲惫 / 动摇 if not in the status.

    A soldier on the running covert action gets that action's COVERT.hours (as 60h) instead of the
    status days. Joined with /, for example 轻伤1d/疲惫, 执行隐秘行动中60h.
    """
    parts = []
    status = s.use("status")
    # The status text is "available" only for an active, Ready soldier; skip it then.
    if status and (s.get("hq_status") != "eStatus_Active" or s.get("mental_t") != "eMentalState_Ready"):
        h = covert_hours(rep).get(s.get("id")) if s.get("hq_status") == "eStatus_CovertAction" else None
        if h is not None:
            parts.append(f"{status}{h}h")
        else:
            n, unit = s.use("status_n"), s.use("status_unit")
            parts.append(f"{status}{n}{STATUS_UNIT.get(unit, unit)}" if n else status)
    m = mental(s)
    if m and not any(p.startswith(m) for p in parts):
        s.use("mental_t")
        parts.append(m)
    return "/".join(parts)


def appear(rep, pct):
    """Return a Chosen's appear_pct as the reports write it.

    When it is 0 and fewer missions than RULES.chosen_gap have passed since any Chosen appeared
    (AVATAR.chosen_missions_since), the game's gap check is why, and the text says so (FORMAT.md, CHOSEN).
    Otherwise pct as it is (None stays None).
    """
    if pct != "0":
        return pct
    av, rules = rep.one("AVATAR"), rep.one("RULES")
    if av is None or rules is None or not av.get("chosen_missions_since") or not rules.get("chosen_gap"):
        return pct
    since, gap = ints(av.get("chosen_missions_since"), -1), ints(rules.get("chosen_gap"), -1)
    if not 0 <= since < gap:
        return pct
    av.use("chosen_missions_since")   # RULES holds config constants: read with get(), as rank_name does.
    return f"0(距上次天选者出场{since}个任务，满{gap}个后才可能出场)"


def de_duration(d):
    """Return how long a DARK_EVENT lasts once active, as the reports write it, or None (one-time event)."""
    if d.get("infinite") == "1":
        d.use("infinite")
        return "永久"
    if d.get("until_supply_drop") == "1":
        d.use("until_supply_drop")
        return "持续到下次补给空投"
    if d.get("dur_d"):
        return f"持续{d.use('dur_d')}天"
    return None


def sitreps(sub):
    """Return a mission's negative sitreps as 'name:effect;…' from M_SITREP, '隐藏' when the mission hides them."""
    out = []
    for s in sub.get("M_SITREP", []):
        if s.get("hidden") == "1":   # The mission hides its sitreps (uiHidden): there are some, names unknown.
            s.use("hidden")
            out.append("隐藏")
        elif s.get("negative") == "1":
            name = s.use("sitrep").replace(";", "；")
            desc = (s.use("desc", None) or "").rstrip("。").strip().replace(";", "；")
            out.append(f"{name}:{desc}" if desc else name)
    return ";".join(out)


def rank_name(rep, n):
    """Return the display name of rank n from RULES.rank_names (ranks 0..max, comma-separated), or None.

    RULES holds config constants; read with get() like the other RULES inputs (footer length budget).
    """
    r = rep.one("RULES")
    names = [x.strip() for x in (r.get("rank_names") or "").split(",")] if r is not None else []
    return names[n] if 0 <= n < len(names) and names[n] else None


def deploy_counts(rep):
    """Return (can_deploy, of_them_tired) over barracks soldiers, by the game's can_deploy."""
    ok = [s for s, _ in rep.soldiers() if s.get("can_deploy") == "1"]
    tired = [s for s in ok if s.get("mental_t") == "eMentalState_Tired"]
    for s in ok:
        s.use("can_deploy")
    return len(ok), len(tired)


def class_counts(rep, top=None):
    """Return {class display name: count} over barracks soldiers (the first top only when given)."""
    sold = rep.soldiers()[:top] if top else rep.soldiers()
    out = {}
    for s, _ in sold:
        out[s.get("class")] = out.get(s.get("class"), 0) + 1
    return out


def perk_buy(sub, ap):
    """Return (count, cheapest) of perks the game marks buyable whose cost fits personal AP ap."""
    costs = sorted(ints(p.get("ap_cost")) for p in sub.get("S_PERK", [])
                   if p.get("can_buy") == "1" and p.get("ap_cost") and ints(p.get("ap_cost")) <= ap)
    return len(costs), (costs[0] if costs else None)


def cost_parts(cost_t):
    """Parse 'Supplies:25,Intel:10' into {'Supplies': 25, 'Intel': 10}."""
    out = {}
    for part in (cost_t or "").split(","):
        if ":" in part:
            k, v = part.rsplit(":", 1)
            try:
                out[k] = out.get(k, 0) + int(v)
            except ValueError:
                pass
    return out


RESOURCE_KEYS = {"Supplies": "supplies", "Intel": "intel", "AlienAlloy": "alloys", "EleriumDust": "elerium",
                 "EleriumCore": "elerium_cores"}
# Display names of those resources as the CN client's cost strings write them (R_AVAIL.cost and the like).
RESOURCE_NAMES = {"Supplies": "补给", "Intel": "情报", "AlienAlloy": "外星合金", "EleriumDust": "超铀水晶",
                  "EleriumCore": "超铀核心"}


def stock(rep):
    """Return {cost template name: amount in stock} for the resources RESOURCES carries."""
    r = rep.one("RESOURCES") or {}
    return {k: ints(r.get(v)) for k, v in RESOURCE_KEYS.items() if r.get(v) is not None}


def resource_gap(rep, costs):
    """Sum cost dicts and compare with stock: return (total, short) where short lists what is missing."""
    total = {}
    for c in costs:
        for k, v in c.items():
            total[k] = total.get(k, 0) + v
    have = stock(rep)
    short = {k: v - have.get(k, 0) for k, v in total.items() if k in have and v > have.get(k, 0)}
    return total, short


def amounts(d, name=None):
    """Return ['150 补给', '10 外星合金'] for {template: amount}, as the CN client's cost text writes amounts.

    name maps a template to its display name (default: RESOURCE_NAMES, else the template).
    """
    name = name or (lambda t: RESOURCE_NAMES.get(t, t))
    return [f"{v} {name(k).replace(',', '，')}" for k, v in d.items()]


def fmt_costs(d, name=None):
    """Return '150 补给,10 外星合金' for {template: amount} (amounts joined)."""
    return ",".join(amounts(d, name))


def first_name(name):
    """Return the first word of a name; the #id after it tells soldiers apart."""
    return (name or "").split()[0] if (name or "").strip() else (name or "")


def ref(name, uid):
    """Return 'first#id', how lists refer to a soldier (the full name is only on its own line)."""
    return f"{first_name(name).replace(',', '，')}#{uid}"


def fmt_deploy(ok, tired):
    """Return soldiers who can deploy as '4' or '4(疲惫1)' when some of them are tired."""
    return f"{ok}(疲惫{tired})" if tired else str(ok)
