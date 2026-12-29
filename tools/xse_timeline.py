"""Timeline report (FORMAT.md, 时间线): what is idle now, what happens until the month-end supply drop,
which missions can be launched, how urgent the Avatar Project is, and where each Chosen stands.

Answers "现在该干什么" after returning to the Avenger and "现在适合打某个天选者吗". Facts and values
computed by the game's rules only (est=1); what to do is the reader's decision.

Records:
- TL_RES: resources, monthly income, soldiers who can deploy now.
- TL_IDLE: lab, proving ground, covert slot idle; idle engineers; empty staff slots someone could fill;
  empty resistance order slots.
- TL_UP: soldiers with a promotion waiting and pairs that can form or raise a bond.
- TL_EV: what is running, sorted by time (projects, training, construction, the scan where the Avenger is, soldiers
  recovering until the month end), and the month end itself. Soldier events carry deploy= (soldiers who can
  deploy after it).
- TL_MIS: missions that can be launched or are about to expire; how many are locked.
- TL_NET: resistance contacts and the regions that can be contacted now.
- TL_SCAN: where the Avenger is and the other scan sites.
- TL_DOOM: Avatar Project meter, timers and the earliest time it can fill (full_min), with what fills it.
- TL_SRC: one line per mission holding Avatar progress.
- TL_CHOSEN: one line per Chosen.
- TL_HIT: only with facility=<mission id>: what destroying that alien facility now changes; during the lose
  countdown also whether it stops the countdown (stops_timer) and when the paused timers resume (resume_h).

Game constants come from RULES only; a value that needs a missing RULES field says 不可算(缺RULES).
"""
import math

import xse_query as xq
import xse_report as xr

HORIZON_H = 24 * 365 * 3      # full_min looks this far ahead at most.
FACILITY_SOURCE = "MissionSource_AlienNetwork"
FORTRESS_SOURCE = "MissionSource_Final"
STRONGHOLD_SOURCE = "MissionSource_ChosenStronghold"
NEW_CONSTRUCTION_DE = "DarkEvent_NewConstruction"
NOT_COMPUTABLE_RULES = "不可算(缺RULES)"


# --- parsing helpers ---------------------------------------------------------------------------

def span(s):
    """Parse '950-1050' into (950, 1050); a single number gives (n, n). Return None if unparsable."""
    try:
        parts = [float(x) for x in str(s).split("-")]
    except ValueError:
        return None
    if not parts or len(parts) > 2:
        return None
    lo, hi = parts[0], parts[-1]
    return (int(lo) if lo == int(lo) else lo, int(hi) if hi == int(hi) else hi)


def add_max(s):
    """Return the largest amount in a doom roll table such as '1:75,2:25', or None."""
    vals = []
    for part in str(s or "").split(","):
        a = part.split(":")[0].strip()
        if a.isdigit():
            vals.append(int(a))
    return max(vals) if vals else None


def tpl_ints(s):
    """Parse 'Template:1,Other:2' into {'Template': 1, 'Other': 2}."""
    out = {}
    for part in str(s or "").split(","):
        if ":" in part:
            k, v = part.rsplit(":", 1)
            if v.strip().lstrip("-").isdigit():
                out[k.strip()] = int(v)
    return out


def hours(b, h):
    """Add h (hours from now) to line b; days are left out to save length (the UI shows ceil(h/24))."""
    return b.add("h", h)


def ui_hours(s):
    """Return the hours a soldier status 'n 天/小时' stands for, rounded up as the UI rounds days, or None."""
    n = xr.ints(s.get("status_n"), None)
    if n is None:
        return None
    return n if s.get("status_unit") == "小时" else n * 24


# --- Avatar Project: earliest fill by the game's rules ------------------------------------------

def round_ue(x):
    """Round like UnrealScript Round() for the non-negative values used here (halves go up)."""
    return int(math.floor(x + 0.5))


def clamp_ue(v, a, b):
    """Clamp like UnrealScript Clamp(V, A, B): A when V < A, else at most B."""
    return a if v < a else (v if v < b else b)


def full_min_hours(cur, mx, *, fac_first, fac_iv, fac_add, fort_first, fort_iv, fort_add,
                   build_first, build_iv, room, start_add, bursts=0, sabotage_at=(), sabotage_doom=0,
                   horizon=HORIZON_H, detail=None):
    """Return the earliest hour the doom meter can reach mx, or None if not within horizon.

    Every timer fires at its earliest possible time and every roll gives its maximum
    (XComGameState_HeadquartersAlien, X2StrategyElement_DefaultAlienAI):
    - facility ticks at fac_first, then every fac_iv hours, each +fac_add; fac_first None: no facility now,
      so no facility timer until the first build;
    - fortress ticks at fort_first, then every fort_iv hours, each +fort_add (fort_first None: no timer);
    - new facilities at build_first, then every build_iv hours, room of them at most, each starting with
      +start_add (FacilityStartingDoom). A build starts the facility timer when there was no facility, and otherwise may only
      bring it forward to build + fac_iv (BuildFacilityAction: UpdateFacilityDoomHours(true));
    - bursts: doom added at once (pending breakthrough dark events at their earliest, which is now);
    - sabotage_at: month ends where the Sabotage order removes sabotage_doom (only while doom > 0).
    At equal times additions come first, so the result stays a lower bound.
    detail: a dict that gets what the timers added up to that hour: fac, fort, build (doom added) and
    sab (doom the Sabotage order removed).
    """
    if fac_iv <= 0 or fort_iv <= 0 or build_iv <= 0:
        raise ValueError("timer intervals must be positive")
    got = {"fac": 0, "fort": 0, "build": 0, "sab": 0}
    if detail is not None:
        detail.update(got)
    d = min(mx, cur + bursts)
    if d >= mx:
        return 0
    t_fac, t_fort = fac_first, fort_first
    t_build = build_first if room > 0 else None
    sab = sorted(sabotage_at)
    while True:
        t = min((x for x in (t_fac, t_fort, t_build) if x is not None), default=None)
        if sab and (t is None or sab[0] < t):
            if sab[0] > horizon:
                return None
            got["sab"] += d - max(0, d - sabotage_doom)
            d = max(0, d - sabotage_doom)
            sab.pop(0)
            continue
        if t is None or t > horizon:
            return None
        if t_fac == t:
            d += fac_add
            got["fac"] += fac_add
            t_fac += fac_iv
        elif t_fort == t:
            d += fort_add
            got["fort"] += fort_add
            t_fort += fort_iv
        else:
            d += start_add
            got["build"] += start_add
            room -= 1
            t_fac = t + fac_iv if t_fac is None else min(t_fac, t + fac_iv)
            t_build = t + build_iv if room > 0 else None
        if d >= mx:
            if detail is not None:
                detail.update(got)
            return t


def full_min_detail(m, destroy=None):
    """Return (earliest fill hours, what fills it) for doom model m, optionally after destroying a facility now.

    See Timeline.full_min. What fills it is '<doom now>+<source><amount>…', for example 7+秘密≤2+设施≤2+要塞≤1:
    突破 pending breakthrough dark events (amount fixed, earliest date taken); 秘密 secret dark events taken as
    the largest breakthrough; 设施, 要塞, 新设施 facility ticks, fortress ticks and new facilities up to that hour;
    -破坏 the Sabotage order. ≤ marks a worst-case assumption (largest roll, earliest timer).
    """
    cur, fac_n, a = m["cur"], m["fac_n"], m["accel"]
    fac_first = m["fac_first"] if fac_n > 0 else None
    fort_first, build_first = m["fort_first"], m["build_first"]
    fac_iv, fort_iv, build_iv = (m["fac_iv"], m["fort_iv"], m["build_iv"]) if destroy is not None else (
        round_ue(m["fac_iv"] * a), round_ue(m["fort_iv"] * a), round_ue(m["build_iv"] * a))
    if destroy is not None:
        dh = m["destroy_h"]
        cur = max(0, cur - destroy)
        fac_n -= 1
        g = m["grace"]
        fac_first = None if fac_n <= 0 else fac_first / a + dh + g
        fort_first = fort_first / a + dh + g
        build_first = build_iv if build_first is None else build_first / a + dh + g
    best = None
    # j secret dark events taken as New Construction, the rest as the largest breakthrough.
    for j in range(m["secrets"] + 1):
        first = build_first
        if first is not None:
            first = max(0, first - m["cut_h"] * (m["cuts"] + j))
        detail = {}
        secret = m["secret_doom"] * (m["secrets"] - j)
        h = full_min_hours(cur, m["mx"], fac_first=fac_first, fac_iv=fac_iv, fac_add=m["fac_add"],
                           fort_first=fort_first, fort_iv=fort_iv, fort_add=m["fort_add"],
                           build_first=first, build_iv=build_iv, room=m["fac_max"] - fac_n,
                           start_add=m["start_add"], bursts=m["bursts"] + secret,
                           sabotage_at=m["sabotage_at"], sabotage_doom=m["sabotage_doom"], detail=detail)
        if h is not None and (best is None or h < best[0]):
            parts = [str(cur)]
            for name, v, exact in (("突破", m["bursts"], True), ("秘密", secret, False),
                                   ("设施", detail["fac"], False), ("要塞", detail["fort"], False),
                                   ("新设施", detail["build"], False)):
                if v:
                    parts.append(f"+{name}{v}" if exact else f"+{name}≤{v}")
            if detail["sab"]:
                parts.append(f"-破坏{detail['sab']}")
            best = (h, "".join(parts))
    return best if best is not None else (None, None)


class Timeline(xr.Report):
    NAME = "timeline"
    VERSION = 3

    def __init__(self, log, ex, visibility="player", facility=None):
        super().__init__(log, ex, visibility)
        self.facility = str(facility).strip() if facility not in (None, "") else None
        self.missions = {m.get("id"): m for m in self.recs("MISSION")}
        self.rules = self.one("RULES")

    # --- shared facts --------------------------------------------------------------------------
    def month_end(self):
        """Return hours to the month-end supply drop (RES_NETWORK.month_end_h), or None without RES_NETWORK."""
        net = self.one("RES_NETWORK")
        if net is not None and net.get("month_end_h"):
            return xr.ints(net.use("month_end_h"))
        return None

    def rule(self, key):
        """Return RULES[key], or None.

        RULES holds config constants (uiHidden only because no screen shows them). They feed est=1
        values, so they are read with get() to keep them out of the footer, which has a length budget.
        """
        v = self.rules.get(key) if self.rules is not None else None
        return v if v not in (None, "") else None

    def rule_int(self, key):
        """Return RULES[key] as an int, or None when missing or not a number."""
        v = self.rule(key)
        return xr.ints(v, None) if v is not None else None

    def month_h(self):
        """Return the shortest time between two month ends (RULES.month_h minimum), or None.

        ResHQ.OnEndOfMonth schedules the next month end month_h hours after the month end really ran
        (SetProjectedMonthInterval), so later month ends come at this interval at the earliest.
        """
        h = span(self.rule("month_h"))
        return h[0] if h and h[0] > 0 else None

    def kn_levels(self):
        """Return RULES.kn_levels (top score of each knowledge level) as 5 ints, or None."""
        parts = [xr.ints(x, None) for x in (self.rule("kn_levels") or "").split(",")]
        return parts if len(parts) == len(xq.CHOSEN_LEVELS) and None not in parts else None

    # --- soldiers: who can deploy when ------------------------------------------------------------
    def has_soldiers(self):
        """Return True if the export has the soldiers section (deploy counts need it)."""
        return "soldiers" in self.ex.sections

    def roster_plan(self):
        """Return (now_ok, now_tired, events) for barracks soldiers.

        events: [(hours, kind, soldier fields)] when a soldier can deploy again (back from a covert action,
        healed, trained, or no longer Shaken) or gets back to Ready from Tired. An injured soldier who can
        already deploy (a SPARK) changes no count, so their healing is no event.
        Each soldier also gets s['_ready'] (hour they can deploy, 0 now, None unknown) and s['_rested']
        (hour they stop being Tired, 0 not tired, None never within the export's knowledge).
        """
        covert_end, in_action = {}, {}
        for c in self.recs("COVERT"):
            if c.get("status") == "in_progress" and xr.ints(c.get("hours"), -1) >= 0:
                covert_end[c.get("action_id")] = xr.ints(c.use("hours"))
        for st in self.recs("CA_STAFF"):
            if st.get("unit_id") and st.get("action_id") in covert_end:
                in_action[st.get("unit_id")] = st.get("action_id")
        events = []
        now_ok = now_tired = 0
        for s, sub in self.soldiers():
            psi_h = next((xr.ints(t.get("hours")) for t in sub.get("S_PSI_TRAIN", [])
                          if t.get("paused") != "1" and xr.ints(t.get("hours"), -1) >= 0), None)
            will_h = xr.ints(s.use("will_rec_h"), None) if s.get("will_rec_h") else None
            mental = s.get("mental_t")
            hq = s.get("hq_status")
            ready = 0
            if s.get("can_deploy") == "1":
                s.use("can_deploy")
                now_ok += 1
            else:
                parts = []
                if hq == "eStatus_CovertAction":
                    aid = in_action.get(s.get("id"))
                    parts.append(("隐秘行动", covert_end.get(aid) if aid else ui_hours(s)))
                    s["_action"] = aid
                elif hq == "eStatus_Healing":
                    parts.append(("伤愈", ui_hours(s)))
                elif psi_h is not None:
                    parts.append(("灵能训练", psi_h))
                elif hq in ("eStatus_Training", "eStatus_PsiTesting", "eStatus_PsiTraining"):
                    parts.append(("训练", ui_hours(s)))
                elif hq != "eStatus_Active":
                    parts.append(("其他", None))
                if mental == "eMentalState_Shaken":
                    parts.append(("意志", will_h))
                if not parts:
                    parts.append(("其他", None))
                if any(h is None for _, h in parts):
                    ready = None
                else:
                    kind, ready = max(parts, key=lambda p: p[1])
                if ready is not None:
                    events.append((ready, kind, s))
            s["_ready"] = ready
            if mental == "eMentalState_Tired":
                s.use("mental_t")
                s["_rested"] = will_h
                if s.get("can_deploy") == "1":
                    now_tired += 1
                if will_h is not None and (ready is None or will_h > ready):
                    events.append((will_h, "意志", s))
            else:
                s["_rested"] = 0
        return now_ok, now_tired, events

    @staticmethod
    def deploy_at(soldiers, t):
        """Return (can deploy, of them tired) at hour t, by each soldier's _ready and _rested."""
        ok = tired = 0
        for s, _ in soldiers:
            r = s.get("_ready")
            if r is None or r > t:
                continue
            ok += 1
            rest = s.get("_rested")
            if rest is None or rest > t:
                tired += 1
        return ok, tired

    # --- topics ----------------------------------------------------------------------------------
    def resources(self, now_ok, now_tired):
        r = self.one("RESOURCES")
        b = self.line("TL_RES")
        if r is not None:
            for key, src in (("supplies", "supplies"), ("intel", "intel"), ("alloys", "alloys"), ("elerium", "elerium"),
                             ("elerium_cores", "elerium_cores"), ("monthly", "monthly_supplies")):
                b.add(key, r.use(src, None))
        if self.has_soldiers():
            b.add("deploy", xr.fmt_deploy(now_ok, now_tired))
        return [b.text()] if len(b.parts) > 1 else []

    def idle(self):
        b = self.line("TL_IDLE")
        projects = self.recs("R_PROJECT")
        if "research" in self.ex.sections and not any(
                p.get("list") == "labs" and p.get("paused") != "1" for p in projects):
            b.add("lab", "空")
        if "proving_ground" in self.ex.sections:
            header = self.ex.sections["proving_ground"][0]
            if header.value("status") != "no_facility" and not self.recs("PG_QUEUE"):
                b.add("pg", "空")
        covert = self.recs("COVERT")
        if covert and not any(c.get("status") == "in_progress" for c in covert):
            b.add("covert", "空")
        eng = [s for s in self.recs("STAFF") if s.get("type") == "engineer" and s.get("status") == "available"
               and s.get("assignable") == "1"]
        b.add("eng", len(eng) or None)
        rooms = {r.get("room_id"): r for r in self.recs("ROOM")}
        slots = {}
        for s in self.recs("R_STAFF"):
            if s.get("empty") != "1" or s.get("locked") == "1" or s.get("ui_hidden") == "1":
                continue
            if not s.get("candidates") and not xr.ints(s.get("ghosts")):
                continue   # Nobody in the game's drop-down list can fill it now.
            room = rooms.get(s.get("room_id"), {})
            place = room.get("facility") or room.get("feature") or s.get("room_id")
            slots[place] = slots.get(place, 0) + 1
        b.add("slots", [f"{k}:{v}" for k, v in slots.items()])
        if any(c.get("card") for c in self.recs("R_HAND")):
            b.add("cards", sum(1 for o in self.recs("R_ORDER") if o.get("empty") == "1") or None)
        return [b.text()] if len(b.parts) > 1 else []

    def upgrades(self):
        """TL_UP: soldiers whose promotion or perk choice waits, and pairs the game marks ready to bond."""
        b = self.line("TL_UP")
        promo = []
        here = {s.get("id"): s for s, _ in self.soldiers()}
        bonds = []
        for s, sub in self.soldiers():
            if s.get("can_rank_up") == "1" or s.get("perk_available") == "1":
                promo.append(xr.ref(s.use("name"), s.use("id")))
            for c in sub.get("S_COHESION", []):   # Under one of the two only, so each pair comes once.
                mate = here.get(c.get("mate_id"))
                if c.get("ready") == "1" and mate is not None:
                    bonds.append(f"{xr.ref(s.use('name'), s.use('id'))}+{xr.ref(mate.use('name'), mate.use('id'))}"
                                 f"(L{xr.ints(c.use('level')) + 1})")
        b.add("promo", promo).add("bond_up", bonds)
        return [b.text()] if len(b.parts) > 1 else []

    def events(self, me_h, sold_events):
        rows = []   # (sort hours, line)
        # Without RES_NETWORK, one month interval from now; without that either, no limit.
        horizon = me_h if me_h is not None else self.month_h()
        if horizon is None:
            horizon = math.inf
        # Projects run on past the month end and are few: list them all. The horizon only limits recovery.
        for p in self.recs("R_PROJECT"):
            h = xr.ints(p.get("hours"), -1)
            if p.get("paused") == "1" or h < 0:
                continue
            kind = "研究" if p.get("list") == "labs" else "暗影舱"
            b = hours(self.line("TL_EV"), xr.ints(p.use("hours"))).add("kind", kind).add("n", p.use("tech"))
            rows.append((h, b.text()))
        pg = self.recs("PG_QUEUE")
        for i, p in enumerate(pg):
            h = xr.ints(p.get("hours"), -1)
            if h < 0:
                continue
            b = hours(self.line("TL_EV"), xr.ints(p.use("hours"))).add("kind", "试验场").add("n", p.use("tech"))
            b.add("free", "1" if i == len(pg) - 1 else None)
            rows.append((h, b.text()))
        rows += self.construction()
        scan = self.scan_event()
        if scan:
            rows.append(scan)
        # Soldier events, grouped by time and kind (one line per covert action).
        soldiers = self.soldiers()
        rows += self.psi_training(soldiers)
        groups = {}
        for h, kind, s in sold_events:
            if kind == "灵能训练":
                continue   # Has its own line from psi_training.
            # Days from the UI are rounded up: such an event can be up to 23 h earlier than h.
            early = h - 23 if kind in ("伤愈", "训练") or (kind == "隐秘行动" and not s.get("_action")) else h
            if early > horizon and kind != "隐秘行动":
                continue
            key = (h, h if early > horizon else min(h, horizon), kind, s.get("_action") if kind == "隐秘行动" else None)
            groups.setdefault(key, []).append(s)
        covert = {c.get("action_id"): c for c in self.recs("COVERT")}
        for (h, at, kind, aid), ss in groups.items():
            b = self.line("TL_EV")
            if kind in ("伤愈", "训练") or (kind == "隐秘行动" and not aid):
                b.add("d", -(-h // 24))
            else:
                hours(b, h)
            b.add("kind", kind)
            if aid:
                c = covert.get(aid, {})
                b.add("id", c.use("action_id", None) if c else aid).add("n", c.use("action", None) if c else None)
            b.add("back", [xr.ref(s.use("name"), s.use("id")) for s in ss])
            b.add("deploy", xr.fmt_deploy(*self.deploy_at(soldiers, h))).est()
            # Sort by h, the time the deploy count is for; a UI-day event that may still come before the
            # month end stays before the month-end line.
            rows.append((at, b.text()))
        if me_h is not None:
            b = hours(self.line("TL_EV"), me_h).add("kind", "月末")
            if self.has_soldiers():
                b.add("deploy", xr.fmt_deploy(*self.deploy_at(soldiers, me_h))).est()
            rows.append((me_h, b.text()))
        rows.sort(key=lambda x: x[0])
        return [r for _, r in rows]

    def psi_training(self, soldiers):
        """Return TL_EV rows for running psi training (S_PSI_TRAIN has hours; most of these soldiers can deploy)."""
        rows = []
        for s, sub in soldiers:
            for t in sub.get("S_PSI_TRAIN", []):
                h = xr.ints(t.get("hours"), -1)
                if t.get("paused") == "1" or h < 0:
                    continue
                b = hours(self.line("TL_EV"), xr.ints(t.use("hours"))).add("kind", "灵能训练")
                b.add("n", t.use("abil", None)).add("who", xr.ref(s.use("name"), s.use("id")))
                if s.get("can_deploy") != "1" and s.get("_ready") == h:   # A rookie comes back when it ends.
                    b.add("deploy", xr.fmt_deploy(*self.deploy_at(soldiers, h))).est()
                rows.append((h, b.text()))
        return rows

    def construction(self):
        """Return TL_EV rows for rooms being built or cleared and facility upgrades being installed."""
        rows = []
        rooms = {r.get("room_id"): r for r in self.recs("ROOM")}
        work = [(r, "建造", r.use("facility", None)) for r in rooms.values() if r.get("state") == "under_construction"]
        work += [(r, "挖掘", r.use("feature", None)) for r in rooms.values() if r.get("state") == "clearing"]
        work += [(u, "升级", u.use("upgrade", None)) for u in self.recs("R_UPGRADE") if u.get("status") == "building"]
        for r, kind, name in work:
            h = xr.ints(r.get("hours"), -1)
            if r.get("paused") == "1" or h < 0:
                continue
            rows.append((h, hours(self.line("TL_EV"), xr.ints(r.use("hours"))).add("kind", kind).add("n", name).text()))
        return rows

    # --- missions, contacts, scan sites ------------------------------------------------------------
    def mission_lines(self):
        """TL_MIS: every mission except the locked ones, which are only counted."""
        out, locked = [], 0
        for m in self.recs("MISSION"):
            # expires_h is a spoiler: Visible leaves it out unless visibility is all.
            if m.get("locked") == "1" and m.get("expiring") != "1" and not m.get("expires_h"):
                locked += 1
                continue
            b = self.line("TL_MIS").add("id", m.use("id")).add("n", m.use("mission"))
            b.add("source_t", m.use("source_t")).add("reg", m.use("region")).add("rw", m.use("reward", None))
            b.add("exp", m.use("expiring", None)).add("exp_h", m.use("expires_h", None))
            b.add("rank_limit", m.use("rank_limit", None))
            if m.get("can_launch") != "1":
                b.add("can_launch", 0).add("locked", m.use("locked", None))
                b.add("launch_block", m.use("launch_block", None))
            out.append(b.text())
        if locked:
            out.append(self.line("TL_MIS").add("locked_n", locked).text())
        return out

    def network(self):
        """TL_NET: contacts used/capacity and the regions the map offers for contact, with cost and scan days."""
        net = self.one("RES_NETWORK")
        if net is None:
            return []
        offers = []
        for r in self.recs("REGION"):
            if r.get("next") != "contact":
                continue
            parts = [r.use("cost", None), f"{r.use('next_days')}天" if r.get("next_days") else None,
                     "买不起" if r.get("afford") == "0" else None]
            offers.append(f"{r.use('region')}({'、'.join(p for p in parts if p)})")
        b = self.line("TL_NET").add("contacts", net.use("contacts", None)).add("contact", offers)
        return [b.text()] if len(b.parts) > 1 else []

    def avenger_at(self):
        """Return (scan site or None, region or None) where the Avenger is (AVENGER.at_id)."""
        av = self.one("AVENGER")
        at = av.get("at_id") if av is not None else None
        if at is None:
            return None, None
        site = next((s for s in self.recs("SCAN_SITE") if s.get("site_id") == at), None)
        return site, None if site else next((r for r in self.recs("REGION") if r.get("region_id") == at), None)

    def scan_event(self):
        """Return the TL_EV row for the scan where the Avenger is, or None.

        est=1: a scan runs only while the Avenger stays there and the player lets time pass. A faction HQ scan
        repeats, and gives something per round only in intel mode (XComGameState_Haven.Update).
        """
        site, region = self.avenger_at()
        b = self.line("TL_EV")
        if site is not None and site.get("scan_h"):
            if site.get("kind") == "faction_hq" and site.get("mode_t") != "ResistanceMode_Intel":
                return None
            h = xr.ints(site.use("scan_h"))
            hours(b, h).add("kind", "扫描").add("id", site.use("site_id")).add("n", site.use("name"))
            left = self.drop_left(site)
            b.add("rw", f"{self.site_reward(site)}({left})" if left else self.site_reward(site))
        elif region is not None and region.get("scan_hours"):
            h = xr.ints(region.use("scan_hours"))
            hours(b, h).add("kind", "扫描").add("id", region.use("region_id")).add("n", self.region_scan(region))
        else:
            return None
        return h, b.est().text()

    @staticmethod
    def region_scan(r):
        return f"{r.use('region')}({'联络' if r.get('scan') == 'contact' else '中继站'})"

    @staticmethod
    def site_reward(s):
        """Return what one scan of site s gives, as the player can know it, or None."""
        if s.get("kind") == "supply_drop":
            return f"{s.use('next_supplies')} 补给" if s.get("next_supplies") else None
        if s.get("kind") == "faction_hq":
            return "情报" if s.get("mode_t") == "ResistanceMode_Intel" else None
        return s.use("reward", None)

    @staticmethod
    def drop_left(s):
        """Return what is left of a supply drop and the days to take it all, as the map shows it.

        None on the last scan, where one scan is all that is left, and for the other sites.
        """
        if s.get("kind") != "supply_drop" or not s.get("next_supplies") or s.get("supplies") == s.get("next_supplies"):
            return None
        return f"全部 {s.use('supplies')} 补给、{s.use('scan_days')} 天"

    def scan_line(self):
        """TL_SCAN: where the Avenger is, and the other scan sites with what they give and the hours of one scan.

        Faction HQs other than the one the Avenger is at are left out: they are always there.
        """
        here, region = self.avenger_at()
        b = self.line("TL_SCAN")
        if here is not None:
            mode = f"({here.use('mode')})" if here.get("mode") else ""
            b.add("here", f"{here.use('name')}{mode}")
        elif region is not None:
            b.add("here", region.use("region"))
        bm = self.one("BLACK_MARKET") or {}
        sites = []
        for s in self.recs("SCAN_SITE"):
            if s.get("kind") == "faction_hq" or s is here:
                continue
            parts = [self.site_reward(s)]
            if s.get("kind") == "black_market":
                parts.append({"open": "开放", "closed": "关闭"}.get(bm.get("state")))
            if s.get("scan_h"):
                parts.append(f"{s.use('scan_h')}h")
            text = "、".join(p for p in parts if p)
            left = self.drop_left(s)
            sites.append(f"{s.use('name')}#{s.use('site_id')}({text}{'；' + left if left else ''})")
        for r in self.recs("REGION"):   # A contact or outpost scan that was started and then left.
            if r.get("scan") and r is not region:
                sites.append(f"{self.region_scan(r)}({r.use('scan_hours')}h)")
        b.add("sites", sites)
        return [b.text()] if len(b.parts) > 1 else []

    # --- Avatar Project --------------------------------------------------------------------------
    def doom_model(self, lose=False):
        """Return (model, None) with the inputs of full_min_hours, or (None, reason) when not computable.

        lose: the lose countdown runs, so every Avatar timer is paused (no spoiler timers in the export)
        and the model is only used for TL_HIT: destroying a facility takes the meter below full, which
        stops the countdown and resumes the timers (AlienAI RevertToStartPhase), each running one after
        RULES.doom_grace_h more hours.
        """
        av = self.one("AVATAR")
        doom = xr.frac(av.get("doom"))
        if doom is None:
            return None, "不可算(无doom)"
        fac_h, fort_h = span(self.rule("fac_doom_h")), span(self.rule("fortress_doom_h"))
        fac_add, fort_add = add_max(self.rule("fac_doom_add")), add_max(self.rule("fortress_doom_add"))
        start_add = add_max(self.rule("fac_start_doom"))
        build_d, fac_max = span(self.rule("fac_build_d")), self.rule_int("fac_max")
        if not (fac_h and fort_h and fac_add and fort_add and start_add and build_d and fac_max is not None):
            return None, NOT_COMPUTABLE_RULES
        grace = self.rule_int("doom_grace_h") if lose else 0
        if grace is None:
            return None, NOT_COMPUTABLE_RULES
        s = 1.0
        if av.get("accelerating") == "1":
            av.use("accelerating")
            try:
                s = float(self.rule("doom_accel"))
            except (TypeError, ValueError):
                return None, NOT_COMPUTABLE_RULES
        fac_n = sum(1 for m in self.recs("MISSION") if m.get("source_t") == FACILITY_SOURCE)
        # Timers: the exact hours are spoilers (visibility=all only); otherwise the earliest is now.
        # Their keys are kept so that TL_HIT can mark itself spoiler=1 as well.
        used = [k for k in ("facility_doom_h", "fortress_doom_h") if av.get(k)]
        fac_first = xr.ints(av.use("facility_doom_h"), None) if av.get("facility_doom_h") else 0
        fort_first = xr.ints(av.use("fortress_doom_h"), None) if av.get("fortress_doom_h") else 0
        # New facilities: the shown weeks are calendar days // 7 (UIAdventOperations), so the build is
        # more than 168w-24 hours away; the earliest is 168w-24. Without weeks and below the cap the
        # build timer may be running unseen (or paused in the lose countdown): its earliest is now.
        build_first = None
        if not lose and av.get("new_facility_weeks") is not None:
            build_first = max(0, 168 * xr.ints(av.use("new_facility_weeks")) - 24)
        elif fac_n < fac_max:
            build_first = 0
        # Pending dark events fire at a hidden date; the earliest is now. A secret one may be a
        # breakthrough or New Construction: full_min tries every split and keeps the earliest.
        breakthrough, cut_d = tpl_ints(self.rule("de_doom")), self.rule_int("de_fac_cut_d")
        bursts, cuts, secrets, de_names = 0, 0, 0, []
        for d in self.recs("DARK_EVENT"):
            if d.get("list") != "pending":
                continue
            if d.get("secret") == "1":
                d.use("secret")
                secrets += 1
                de_names.append("秘密")
            elif d.get("de_t") in breakthrough:
                bursts += breakthrough[d.get("de_t")]
                de_names.append(d.use("de"))
            elif d.get("de_t") == NEW_CONSTRUCTION_DE:
                cuts += 1
                de_names.append(d.use("de"))
        if not breakthrough or ((secrets or cuts) and cut_d is None):
            return None, NOT_COMPUTABLE_RULES
        sabotage = any(o.get("card_t") == "ResCard_Sabotage" for o in self.recs("R_ORDER"))
        me_h = self.month_end()
        sabotage_at, sabotage_doom = [], 0
        if sabotage and me_h is not None:
            month_h, sabotage_doom = self.month_h(), self.rule_int("sabotage_doom")
            if month_h is None or sabotage_doom is None:
                return None, NOT_COMPUTABLE_RULES
            sabotage_at = [me_h + month_h * k for k in range(HORIZON_H // month_h + 1)]
        return {
            "cur": doom[0], "mx": doom[1], "fac_n": fac_n, "spoiler_keys": used,
            # Intervals without acceleration; accel is the doom_accel time scalar while accelerating.
            "accel": s, "fac_first": fac_first, "fac_iv": fac_h[0], "fac_add": fac_add,
            "fort_first": fort_first, "fort_iv": fort_h[0], "fort_add": fort_add,
            "build_first": build_first, "build_iv": build_d[0] * 24, "start_add": start_add,
            "fac_max": fac_max, "destroy_h": self.rule_int("fac_destroy_h"),
            "bursts": bursts, "secrets": secrets, "secret_doom": max(breakthrough.values()),
            "cut_h": 24 * (cut_d or 0), "cuts": cuts, "de": de_names,
            "sabotage_at": sabotage_at, "sabotage_doom": sabotage_doom, "grace": grace,
        }, None

    def full_min(self, m, destroy=None):
        """Return earliest fill hours for model m, optionally after destroying a facility now.

        destroy: the doom on the facility destroyed now. Destroying removes that doom and delays the
        facility and fortress timers and a running build timer by destroy_h (AlienNetworkOnSuccess:
        DelayDoomTimers, DelayFacilityTimer); the last facility stops the facility timer until the next
        one is built; at the cap no build runs, so the build timer starts now (StartBuildingFacilities).
        In the lose countdown the delay is kept and added when the timers resume, on top of the paused
        time left (unknown, at least 0) and the grace period m['grace'] (ResumeDoomTimers(true),
        ResumeFacilityTimer(true)). A build started after the destruction is not paused, so it gets neither.
        Without destroy, acceleration is assumed to last (a lower bound: playing any mission stops it, a
        mission expiring multiplies it again), so every interval is Round(hours * accel). Playing the
        facility mission stops acceleration before the delay (ProcessMissionResults, StopAcceleratingDoom):
        the timers' time left is divided by accel, and later intervals are the normal ones.
        """
        return full_min_detail(m, destroy)[0]

    @staticmethod
    def fmt_days(h, parts=None):
        """Return full_min as floor days, with what fills the meter in brackets: 0天(7+秘密≤2+设施≤2+要塞≤1)."""
        if h is None:
            return "不可算"
        return f"{int(h // 24)}天" + (f"({parts})" if parts else "")

    def doom(self):
        av = self.one("AVATAR")
        if av is None:
            return []
        out = []
        b = self.line("TL_DOOM").add("doom", av.use("doom")).add("meter_hidden", av.use("meter_hidden", None))
        sources = self.recs("DOOM_SOURCE")
        fort = sum(xr.ints(d.get("doom")) for d in sources if d.get("source_t") == FORTRESS_SOURCE)
        b.add("fort", fort or None)
        b.add("fac_n", sum(1 for m in self.recs("MISSION") if m.get("source_t") == FACILITY_SOURCE))
        b.add("new_fac_w", av.use("new_facility_weeks", None)).add("ret_w", av.use("retaliation_weeks", None))
        if av.get("accelerating") == "1":
            b.add("accel", av.use("accelerating"))
        if any(o.get("card_t") == "ResCard_Sabotage" for o in self.recs("R_ORDER")):
            b.add("sabotage", "1")
        if self.all:
            b.add("fac_h", av.use("facility_doom_h", None)).add("fort_h", av.use("fortress_doom_h", None))
        model, why = None, None
        if av.get("lose_timer"):
            b.add("lose_timer", av.use("lose_timer"))
            if self.facility is not None:
                model, why = self.doom_model(lose=True)
        else:
            model, why = self.doom_model()
            if model is None:
                b.add("full_min", why)
            else:
                b.add("de_doom", model["de"]).add("full_min", self.fmt_days(*full_min_detail(model)))
            if model is not None:
                b.est()
        out.append(b.text())
        out += self.doom_sources(sources)
        if self.facility is not None:
            out += self.hit(model, why)
        return out

    def doom_sources(self, sources):
        regions = {r.get("region_id"): r for r in self.recs("REGION")}
        by_t = {r.get("region_t"): rid for rid, r in regions.items()}
        net = self.one("RES_NETWORK")
        _, path = xq.contact_plan(regions, net is not None and net.get("free_contact") == "1")
        out = []
        for d in sources:
            m = self.missions.get(d.get("mission_id"), {})
            b = self.line("TL_SRC").add("id", d.use("mission_id")).add("reg", d.use("region"))
            b.add("doom", d.use("doom"))
            if d.get("source_t") == FORTRESS_SOURCE:
                b.add("n", "要塞")
            if m:
                b.add("can_launch", "0" if m.get("can_launch") != "1" else None).add("locked", m.use("locked", None))
            rid = by_t.get(m.get("region_t")) if m else None
            if rid and m.get("locked") == "1" and regions[rid].get("level") not in ("contact", "outpost"):
                steps = path(rid)
                if steps:
                    b.add("path", "→".join(regions[s].get("region") for s, _, _ in steps))
                    b.add("cost", xr.fmt_costs({"Intel": sum(c for _, c, _ in steps)})).est()
                elif steps is None:
                    b.add("path", "unknown")
            out.append(b.text())
        return out

    def hit(self, model, why):
        """TL_HIT: the earliest fill after destroying facility self.facility now (doom_model reason if not)."""
        fid = self.facility
        m = self.missions.get(fid)
        if m is None or m.get("source_t") != FACILITY_SOURCE:
            return [f"# TL_HIT: {fid} 不是这份导出里的外星设施任务"]
        doom = sum(xr.ints(d.use("doom")) for d in self.recs("DOOM_SOURCE") if d.get("mission_id") == fid)
        b = self.line("TL_HIT").add("id", m.use("id")).add("reg", m.use("region")).add("rm", doom)
        av = self.one("AVATAR")
        est = False
        if av is not None and av.get("lose_timer"):
            # The countdown stops once the meter is below max (AlienAI ShouldRevertToStartPhase): back on the
            # geoscape after the doom removal is shown, the next AlienHQ.Update runs RevertToStartPhase.
            # The paused timers then resume with their time left + fac_destroy_h (DoomHoursToAddOnResume,
            # FacilityHoursToAddOnResume) + the grace period doom_grace_h (ResumeDoomTimers(true)).
            cur = xr.frac(av.get("doom"))
            if cur is None:
                return [b.text()]
            if cur[0] - doom >= cur[1]:
                return [b.add("stops_timer", 0).est().text()]   # still full: the countdown runs on
            b.add("stops_timer", 1)
            est = True
            dh, g = self.rule_int("fac_destroy_h"), self.rule_int("doom_grace_h")
            if dh is not None and g is not None:
                b.add("resume_h", f"{dh + g}(推迟{dh}+宽限{g})")
        if model is None:
            b.add("full_min", why)
        elif model["destroy_h"] is None:
            b.add("full_min", NOT_COMPUTABLE_RULES)
        else:
            for k in model["spoiler_keys"]:
                av.use(k)   # the value below uses them: mark this line spoiler=1 too
            b.add("full_min", self.fmt_days(*full_min_detail(model, destroy=doom)))
            est = True
        return [(b.est() if est else b).text()]

    # --- Chosen ----------------------------------------------------------------------------------
    def knowledge(self, b, c):
        """Add know, me and cap1 for a known Chosen that is not defeated.

        Gains are computed on the raw score CHOSEN.kn_score, which the game compares with RULES.kn_levels
        (CalculateKnowledgeLevel); me and cap1 are written as know is, a percentage of the raider top
        (GetKnowledgePercent). top is the top of the level after CHOSEN.kn_level (GetMaxScoreAtKnowledgeLevel
        keeps the index at raider). CHOSEN.kn_scalar scales each gain as Round(gain * scalar)
        (GetScaledKnowledgeDelta).
        cap1: a capture goes through ModifyKnowledgeScore: score = Clamp(score + gain, 0, top).
        me: EndOfMonthUpdateKnowledgeLevel clamps this month's delta, not the score:
        delta = Clamp(delta + gain, delta, top), so the score may pass top and the raider top, and the new
        level, taken from the score, may be two levels up. The level changes only at the month end.
        """
        names = [name for _, name in xq.CHOSEN_LEVELS]
        k = xr.ints(c.use("knowledge_pct", "0"))
        lv = xr.ints(c.use("kn_level"), None) if c.get("kn_level") else None
        if lv is not None and not 0 <= lv < len(names):
            lv = None
        b.add("know", f"{k}({names[lv]})" if lv is not None else k)
        if lv is None or not c.get("kn_score") or not c.get("kn_delta"):
            return
        # Inputs of est=1 values only, not written themselves: read with get() like RULES, which keeps them
        # out of the footer (length budget).
        score, delta = xr.ints(c.get("kn_score"), None), xr.ints(c.get("kn_delta"), None)
        if score is None or delta is None:
            return
        levels = self.kn_levels()
        scalar = None
        if c.get("kn_scalar"):
            try:
                scalar = float(c.use("kn_scalar"))
            except ValueError:
                scalar = None
        for key, rule in (("me", "kn_month"), ("cap1", "kn_capture")):
            gain = self.rule_int(rule)
            if levels is None or levels[-1] <= 0 or gain is None:
                b.add(key, NOT_COMPUTABLE_RULES)
                continue
            if scalar is not None:
                gain = round_ue(gain * scalar)
            top = levels[min(lv + 1, len(levels) - 1)]
            if key == "cap1":
                v = clamp_ue(score + gain, 0, top)
            else:
                v = (score - delta) + clamp_ue(delta + gain, delta, top)
            new = next((i for i, t in enumerate(levels) if v <= t), len(levels) - 1)
            pct = round_ue(v / levels[-1] * 100)
            b.add(key, f"{pct}({names[new]})" if new != lv else pct)

    def chosen(self):
        factions = {f.get("faction_t"): f for f in self.recs("FACTION")}
        covert = self.recs("COVERT")
        staff = {}
        for st in self.recs("CA_STAFF"):
            staff.setdefault(st.get("action_id"), []).append(st)
        captured = [f for f in self.recs("SOLDIER") if f.get("captured") == "1"]
        strongholds = {}
        for main, kids in xq.group_section(self.ex.sections["missions"][1], self.ex.spec) \
                if "missions" in self.ex.sections else []:
            if main.type == "MISSION" and main.value("source_t") == STRONGHOLD_SOURCE:
                for k in kids:
                    if k.type == "M_CHOSEN":
                        strongholds[k.value("chosen_t")] = self.vis.fields(main)
        out = []
        for c in self.recs("CHOSEN"):
            b = self.line("TL_CHOSEN").add("id", c.use("chosen_id"))
            if c.get("known") != "1":
                out.append(b.add("known", "0").text())
                continue
            b.add("n", c.use("class", None))
            mine = [s for s in captured if s.get("captor_id") == c.get("chosen_id")]
            if c.get("defeated") == "1":
                if not mine:
                    continue   # A defeated Chosen holding nobody no longer matters for planning.
                b.add("defeated", c.use("defeated"))
                b.add("captured", [xr.ref(s.use("name"), s.use("id")) for s in mine])
                out.append(b.text())
                continue
            self.knowledge(b, c)
            b.add("scalar", c.use("kn_scalar", None))
            b.add("appear", xr.appear(self, c.use("appear_pct", None)))
            b.add("act", c.use("action", None))
            rival = c.get("rival_faction_t")
            if c.get("action_t") in xq.CHOSEN_COUNTERABLE:
                ids = [a.get("action_id") for a in covert if a.get("action_t") == "CovertAction_CancelChosenActivity"
                       and a.get("faction_t") == rival]
                b.add("counter", "可挡" + (":" + "、".join(ids) if ids else ""))
            elif c.get("action_t") in xq.CHOSEN_NOT_COUNTERABLE:
                b.add("counter", "挡不了")
            if c.get("hunt_stage") is not None:
                steps = self.rule_int("hunt_steps")
                b.add("hunt", f"{c.use('hunt_stage')}/{steps if steps is not None else NOT_COMPUTABLE_RULES}")
            steps = []
            for a in covert:
                if a.get("action_t") not in xq.HUNT_STEPS or a.get("faction_t") != rival:
                    continue
                if a.get("status") == "in_progress":
                    steps.append(f"{a.get('action_id')}:进行中")
                    continue
                req = [xr.ints(s.get("min_rank")) for s in staff.get(a.get("action_id"), [])
                       if s.get("min_rank") and s.get("required") == "1"]
                nxt = f"{a.get('action_id')}:{a.get('days')}天"
                if req:   # Rank names from RULES.rank_names; without them the rank number.
                    nxt += f":{xr.rank_name(self, max(req)) or f'军衔{max(req)}'}+"
                steps.append(nxt)
            b.add("hunt_next", steps)
            sh = strongholds.get(c.get("chosen_t"))
            if sh:
                state = "可打" if sh.get("can_launch") == "1" else ("锁" if sh.get("locked") == "1" else "不可打")
                b.add("sh", f"{sh.use('id')}({state})")
            self.hero(b, factions.get(rival))
            b.add("captured", [xr.ref(s.use("name"), s.use("id")) for s in mine])
            out.append(b.est().text())
        return out

    def hero(self, b, faction):
        """Add the rival faction's hero class and who of that class can deploy (v13 FACTION.hero_class_t)."""
        if not faction or not faction.get("hero_class_t"):
            return
        cls_t = faction.use("hero_class_t")
        mine = [s for s, _ in self.soldiers() if s.get("class_t") == cls_t]
        ok = [s for s in mine if s.get("can_deploy") == "1"]
        if ok:
            b.add("hero_ok", [xr.ref(s.use("name"), s.use("id")) + ("(疲惫)" if xr.mental(s) == "疲惫" else "")
                              for s in ok])
        elif mine:
            # Nobody of the class can deploy (a tired soldier can, and is in hero_ok): reasons as GU_CTX out.
            b.add("hero_out", [f"{xr.ref(s.use('name'), s.use('id'))}({xr.soldier_reason(self, s)})" for s in mine])
        else:
            b.add("hero", "未招募")

    # --- build -----------------------------------------------------------------------------------
    def body(self):
        now_ok, now_tired, sold_events = self.roster_plan()
        me_h = self.month_end()
        return (self.resources(now_ok, now_tired) + self.idle() + self.upgrades() + self.events(me_h, sold_events)
                + self.mission_lines() + self.network() + self.scan_line() + self.doom() + self.chosen())


def timeline_text(log_path=None, visibility="player", facility=None) -> str:
    """Build the timeline report over the latest export (FORMAT.md, 时间线)."""
    return xr.run(Timeline, log_path, visibility, facility=facility)
