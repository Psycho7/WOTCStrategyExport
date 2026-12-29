"""Sortie report (FORMAT.md, 出击准备): for the selected mission, whom to bring and with what.

Used on the squad select screen, often two or three times per mission ("pick soldiers" →
"check the loadout" → "check again after changes"). Facts only; whom to bring is the reader's decision.

Records:
- SF_MIS: the mission (id, name, template, region, difficulty, squad size, rewards, negative sitreps).
- SF_ENEMY: the shadow chamber panel (player view) or the cached enemy list (visibility=all, spoiler);
  cache=<M_ENEMIES.status> when there is no list.
- SF_CHOSEN: the Chosen on this mission, with knowledge and its level, revealed strengths and weaknesses.
Soldiers in lists are first-name#id (xse_report.ref); the full name is only on the soldier's own line.
- SF / SF_GEAR: full tier, two lines per soldier: soldiers in the squad (SOLDIER.in_squad=1),
  or the soldiers named in `who`.
- SF_SUM: summary tier, one line for every other soldier who can deploy (SOLDIER.can_deploy=1).
- SF_HOLD: Chosen weapons and weapons with upgrades that soldiers outside the full tier hold, deployable
  or not (captured soldiers left out), one line per kind; kinds with nothing are left out.
- SF_INV: what the storage holds for a loadout, one line per kind; kinds with nothing are left out.
  Infinite items are not listed, except weapons better than one in use (no count then); Tactical
  Legacy items that cannot be equipped (INV.tle_lock) are not listed.
"""
import xse_report as xr

SQUAD_SCREEN = "UISquadSelect"
UNIT = {"天": "d", "小时": "h"}
NO_UTIL = {"XPad"}   # Hacking pad: every soldier carries it and it takes no utility slot (FORMAT.md S_ITEM).
WEAPON_SLOTS = ("eInvSlot_PrimaryWeapon", "eInvSlot_SecondaryWeapon")
CHOSEN_WEAPON = "Chosen"   # Chosen weapon templates: ChosenRifle_XCOM, ChosenShotgun_XCOM, ChosenSword_XCOM …
GEAR_SLOTS = (("pri", "eInvSlot_PrimaryWeapon"), ("sec", "eInvSlot_SecondaryWeapon"), ("armor", "eInvSlot_Armor"),
              ("heavy", "eInvSlot_HeavyWeapon"), ("gren", "eInvSlot_GrenadePocket"), ("ammo", "eInvSlot_AmmoPocket"))
# Storage kinds in output order. ItemCat values come from the item templates (X2*Template.ItemCat);
# the export keeps the case of the first use, so they are compared in lower case.
INV_KINDS = ("ammo", "grenade", "util", "heavy", "upg", "pcs", "weapon", "armor")
UTIL_CATS = {"tech", "defense", "heal", "psidefense"}   # medikits, mimic beacon, scanners, vests, mind shield


def _nm(s):
    """Return a display name safe inside a comma list (an ASCII comma becomes a full-width one)."""
    return (s or "").replace(",", "，")


def _pcs_name(s):
    """Drop the shared '个人战斗芯片：' style prefix of combat sim names; the rest names the chip."""
    s = s or ""
    return s.split("：", 1)[1].strip() if "：" in s else s


def _status(s):
    """Return the barracks status with its days (e.g. 受伤11d) when the soldier is not simply active."""
    if s.get("hq_status") == "eStatus_Active" or not s.get("status_n"):
        return None
    n, unit = s.use("status_n"), s.use("status_unit")
    return f"{s.use('status')}{n}{UNIT.get(unit, unit)}"


def _stat(s, key):
    """Return base+ability value, with '+gear' appended when gear adds to it (as the soldier panel shows)."""
    base = xr.ints(s.use(key, "0")) + xr.ints(s.use(f"{key}_abil", "0"))
    gear = xr.ints(s.use(f"{key}_gear", "0"))
    return f"{base}+{gear}" if gear else str(base)


def _inner(parts):
    """Join a list nested inside one list item with 、 so it never collides with the list's commas."""
    return "、".join(_nm(p).strip() for p in parts if p and p.strip())


def _types(names, templates):
    """Return enemy types as 'display/template', pairing the two lists by position.

    Without a template for an entry (no crew_t, lists of different length, or Unknown) the name stays alone.
    """
    names = [n.strip() for n in names if n.strip()]
    templates = [t.strip() for t in templates] if len(templates) == len(names) else [""] * len(names)
    return [f"{_nm(n)}/{t}" if t and t != "Unknown" else _nm(n) for n, t in zip(names, templates)]


def _kills(s):
    """Return kills as the panel shows them, with (晋升a/b) promotion progress when the export has it."""
    k = s.use("kills", None)
    if k is None or s.get("rank_kills") is None or s.get("rank_kills_next") is None:
        return k
    return f"{k}(晋升{s.use('rank_kills')}/{s.use('rank_kills_next')})"


def _weapon(it):
    """Return 'name[upgrade、… used/slots]', 'name[used/slots]', or the bare name."""
    name = _nm(it.use("item"))
    upg = it.use("upgrades", "").split(",") if it.get("upgrades") else []
    slots = f"{it.use('upg_used', '0')}/{it.use('upg_slots')}" if it.get("upg_slots") else ""
    inner = " ".join(p for p in (_inner(upg), slots) if p)
    return f"{name}[{inner}]" if inner else name


class Sortie(xr.Report):
    NAME = "sortie"
    VERSION = 3

    def __init__(self, log, ex, visibility="player", mission=None, who=None):
        super().__init__(log, ex, visibility)
        self.mission = str(mission).strip() if mission not in (None, "") else None
        if isinstance(who, str):
            who = [who]
        # The CLI repeats --who; MCP passes one string. Either may hold a comma list.
        self.who = [w.strip() for x in (who or []) for w in str(x).split(",") if w.strip()]
        self.notes = []

    # --- mission ---------------------------------------------------------------------------------
    def pick_mission(self):
        """Return (mission fields, subs) for the mission param or BEGIN.selected_mission, else None."""
        want = self.mission or self.ex.begin.value("selected_mission")
        if not want:
            return None, "no mission selected in this export"
        for m, sub in self.groups("missions"):
            if m.type == "MISSION" and m.get("id") == want:
                return (m, sub), None
        return None, f"mission {want} is not in this export"

    def mission_error(self, why):
        out = [f"# error: {why} (screen={self.ex.begin.value('screen')}); pass mission=<id> "
               "(the squad select and mission screens export the selected mission)"]
        ok = [f"{m.use('id')} {m.use('mission')}" for m, _ in self.groups("missions")
              if m.type == "MISSION" and m.get("can_launch") == "1"]
        if ok:
            out.append("# missions that can launch: " + ", ".join(ok))
        return out

    def mission_line(self, m, sub):
        b = self.line("SF_MIS").add("id", m.use("id")).add("n", m.use("mission")).add("t", m.use("mission_t"))
        b.add("source_t", m.use("source_t", None))
        b.add("reg", m.use("region", None)).add("diff", m.use("difficulty", None)).add("max", m.use("squad_max", None))
        b.add("rank_limit", m.use("rank_limit", None))
        if m.get("expiring") == "1":
            b.add("exp", m.use("expiring"))
        if self.all:
            b.add("exp_h", m.use("expires_h", None))
        # A unit reward's text already names its rank and class (GetPersonnelRewardString).
        rewards = [_nm(r.use("reward")) for r in sub.get("M_REWARD", []) if r.get("reward")]
        b.add("rw", rewards or m.use("reward", None))
        b.add("sitrep", xr.sitreps(sub))
        if m.get("can_launch") == "0":
            b.add("can_launch", m.use("can_launch")).add("launch_block", m.use("launch_block", None))
        return b.text()

    def enemy_line(self, mid, sub):
        out = []
        for e in sub.get("M_ENEMIES", []):
            b = self.line("SF_ENEMY").add("id", mid)
            if e.get("status") != "ok":
                out.append(b.add("cache", e.use("status")).text())   # status= is the soldier status key
                continue
            if self.all and e.get("count") is not None:
                b.add("cnt", e.use("count"))
                b.add("types", _types(e.use("types", "").split(","), e.use("types_t", "").split(",")))
                if xr.ints(e.get("unknown_types")):
                    b.add("unknown", e.use("unknown_types"))
            else:
                b.add("cnt", e.use("shadow_count", None))
                crew_t = e.use("crew_t").split(",") if e.get("crew_t") else []
                b.add("types", _types(e.use("shadow_crew", "").split(","), crew_t))
            out.append(b.text())
        return out

    def chosen_lines(self, sub):
        out = []
        chosen = {c.get("chosen_t"): c for c in self.recs("CHOSEN") if c.get("known") == "1"}
        for mc in sub.get("M_CHOSEN", []):
            c = chosen.get(mc.get("chosen_t"))
            b = self.line("SF_CHOSEN").add("id", c.use("chosen_id") if c else None)
            b.add("n", mc.use("class", None) or mc.use("chosen")).add("t", mc.use("chosen_t"))
            if c is not None:
                # The level is the game's (kn_level), set at month end; mid-month pct may be past its range.
                k = xr.ints(c.use("knowledge_pct", "0"))
                lv = xr.ints(c.use("kn_level"), None) if c.get("kn_level") else None
                names = [name for _, name in xr.xq.CHOSEN_LEVELS]
                b.add("know", f"{k}({names[lv]})" if lv is not None and 0 <= lv < len(names) else k)
                # What each trait does matters only when the Chosen may appear (appear_pct missing = may appear).
                effects = mc.get("appear_pct") != "0"
                traits = {"strength": [], "weakness": []}
                for t in self.recs("CHOSEN_TRAIT"):
                    if t.get("chosen_id") != c.get("chosen_id") or t.get("kind") not in traits:
                        continue
                    if t.get("hidden") == "1":
                        traits[t.get("kind")].append("未揭示")
                        continue
                    name = _nm(t.use("trait"))
                    desc = (t.use("desc", None) or "").rstrip("。").strip().replace(";", "；") if effects else ""
                    traits[t.get("kind")].append(f"{name}:{desc}" if desc else name)
                sep = ";" if effects else ","
                b.add("str", sep.join(traits["strength"])).add("weak", sep.join(traits["weakness"]))
            b.add("appear", xr.appear(self, mc.use("appear_pct", None)))
            if self.all:
                b.add("spawns", mc.use("spawns", None))
            out.append(b.text())
        return out

    # --- soldiers --------------------------------------------------------------------------------
    def pick_full(self):
        """Return the full-tier soldiers: the ones named in who, else the ones in the squad."""
        soldiers = self.soldiers()
        if not self.who:
            full = [(s, sub) for s, sub in soldiers if s.get("in_squad") == "1"]
            for s, _ in full:
                s.use("in_squad")
            if full and self.ex.begin.value("screen") != SQUAD_SCREEN:
                self.notes.append("# not on the squad screen: in_squad=1 is the last squad's soldiers who can "
                                  "still go on missions (FORMAT.md SOLDIER 的 in_squad); pass who= to choose others")
            if not full:
                self.notes.append("# nobody is in the squad: every soldier who can deploy is in SF_SUM; "
                                  "pass who= for the full lines")
            return full
        picked, seen = [], set()
        for w in self.who:
            low = w.lower()
            hits = [g for g in soldiers if g[0].get("id") == w]
            hits = hits or [g for g in soldiers if low in (g[0].get("name", "").lower(),
                                                           g[0].get("nick", "").strip("'").lower())]
            hits = hits or [g for g in soldiers if low in g[0].get("name", "").lower()]
            if not hits:
                self.notes.append(f"# who: no soldier with id or name '{w}'")
            elif len(hits) > 1:
                self.notes.append(f"# who: '{w}' matches {len(hits)} soldiers: "
                                  + ", ".join(f"{g[0].get('name')}#{g[0].get('id')}" for g in hits))
            for g in hits:
                if g[0].get("id") not in seen:
                    seen.add(g[0].get("id"))
                    picked.append(g)
        ids = {g[0].get("id") for g in picked}
        return [g for g in soldiers if g[0].get("id") in ids]   # roster order

    def ready_pairs(self):
        """Return {id: [(mate_id, mate fields)]} for pairs the game marks ready to bond (S_COHESION ready=1).

        S_COHESION sits under the lower id only, so each pair is added both ways. Only barracks soldiers count.
        """
        here = {s.get("id"): s for s, _ in self.soldiers()}
        pairs = {}
        for s, sub in self.soldiers():
            for c in sub.get("S_COHESION", []):
                if c.get("ready") == "1" and c.get("mate_id") in here:
                    c.use("ready")
                    pairs.setdefault(s.get("id"), []).append(c.get("mate_id"))
                    pairs.setdefault(c.get("mate_id"), []).append(s.get("id"))
        return pairs, here

    def full_lines(self, s, sub, pairs, here):
        sid = s.use("id")
        b = self.line("SF").add("id", sid).add("n", _nm(s.use("name"))).add("r", s.use("rank"))
        b.add("c", s.use("class")).add("ci", s.use("comint", None))
        if s.get("can_deploy") != "1":
            b.add("can_deploy", s.use("can_deploy", "0"))
        b.add("status", _status(s))
        b.add("hp", xr.not_full(s.use("hp", None))).add("will", s.use("will", None))
        m = xr.mental(s)
        if m:
            s.use("mental_t")
        b.add("m", m)
        b.add("aim", _stat(s, "aim")).add("kills", _kills(s))
        if s.get("class_t") == "PsiOperative":
            b.add("psi", _stat(s, "psi"))
        ap = xr.ints(s.use("ap", "0")) if s.get("ap") else 0
        est = False
        if ap:
            costs = sorted(xr.ints(p.use("ap_cost")) for p in sub.get("S_PERK", [])
                           if p.get("can_buy") == "1" and p.get("ap_cost") and xr.ints(p.get("ap_cost")) <= ap)
            b.add("ap", f"{ap}(可买{len(costs)},最低{costs[0]})" if costs else ap)
            est = bool(costs)
        bond = (sub.get("S_BOND") or [None])[0]
        mates = pairs.get(sid, [])
        if bond:
            lvl = xr.ints(bond.use("level"))
            up = f"(可升{lvl + 1})" if bond.get("mate_id") in mates else ""
            b.add("bond", f"{xr.ref(bond.use('mate'), bond.use('mate_id'))} L{lvl}{up}")
        else:
            b.add("bond_ready", [xr.ref(here[i].get("name"), i) for i in mates])
        b.add("trait", [_nm(t.use("trait")) for t in sub.get("S_TRAIT", []) if t.get("positive") != "1"])
        b.add("abil", [_nm(a.use("abil")) for a in sub.get("S_ABIL", [])])
        if est:
            b.est()
        return [b.text(), self.gear_line(s, sub)]

    def gear_line(self, s, sub):
        by_slot = {}
        for it in sub.get("S_ITEM", []):
            if it.get("item"):
                by_slot.setdefault(it.get("slot"), []).append(it)
        b = self.line("SF_GEAR").add("id", s.get("id"))
        for key, slot in GEAR_SLOTS:
            items = by_slot.get(slot, [])
            b.add(key, [_weapon(it) if key in ("pri", "sec") else _nm(it.use("item")) for it in items])
        slots = xr.ints(s.use("util_slots", "0"))
        if slots:
            util = [_nm(it.use("item")) for it in by_slot.get("eInvSlot_Utility", []) if it.get("item_t") not in NO_UTIL]
            b.add("util", " ".join(p for p in (",".join(util), f"{s.use('util_used', '0')}/{slots}") if p))
        slots = xr.ints(s.use("pcs_slots", "0"))
        if slots:
            pcs = [_nm(_pcs_name(it.use("item"))) for it in by_slot.get("eInvSlot_CombatSim", [])]
            b.add("pcs", " ".join(p for p in (",".join(pcs), f"{len(pcs)}/{slots}") if p))
        return b.text()

    def summary_line(self, s, sub, full_ids, pairs, here):
        sid = s.use("id")
        s.use("can_deploy")
        b = self.line("SF_SUM").add("id", sid).add("n", _nm(s.use("name"))).add("r", s.use("rank"))
        b.add("c", s.use("class")).add("ci", s.use("comint", None)).add("status", _status(s))
        b.add("will", s.use("will", None))
        m = xr.mental(s)
        if m:
            s.use("mental_t")
        b.add("m", m).add("kills", _kills(s))
        bond = (sub.get("S_BOND") or [None])[0]
        if bond:
            b.add("bond", f"{xr.ref(bond.use('mate'), bond.use('mate_id'))} L{xr.ints(bond.use('level'))}")
        b.add("bond_ready", [xr.ref(here[i].get("name"), i) for i in pairs.get(sid, []) if i in full_ids])
        return b.text()

    def hold_lines(self, full_ids):
        """Return SF_HOLD lines: who outside the full tier holds a Chosen weapon or a weapon with upgrades."""
        kinds = {"chosen": [], "upg": []}
        for s, sub in self.soldiers():
            if s.get("id") in full_ids or s.get("captured") == "1":
                continue
            who = None
            for it in sub.get("S_ITEM", []):
                if it.get("slot") not in WEAPON_SLOTS or not it.get("item"):
                    continue
                if (it.get("item_t") or "").startswith(CHOSEN_WEAPON):
                    kind = "chosen"
                elif it.get("upgrades"):
                    kind = "upg"
                else:
                    continue
                n = len(it.use("upgrades").split(",")) if it.get("upgrades") else 0
                text = _nm(it.use("item")) + (f"({n}配件)" if n else "")
                it.use("item_t")
                who = who or xr.ref(s.use("name"), s.use("id"))
                kinds[kind].append(f"{text}:{who}")
        return [self.line("SF_HOLD").add("kind", k).add("items", v).text() for k, v in kinds.items() if v]

    # --- storage ---------------------------------------------------------------------------------
    def inv_kind(self, i):
        cat, wcat = (i.get("cat") or "").lower(), i.get("weapon_cat")
        if cat == "ammo":
            return "ammo"
        if cat == "grenade":
            return "grenade"
        if cat == "upgrade":
            return "upg"
        if cat == "combatsim":
            return "pcs"
        if cat == "armor":
            return "armor"
        if cat == "weapon":
            return "heavy" if wcat == "heavy" else "weapon"
        # Equippable utility items; datapads (utility, but plain items) have no weapon_cat and are skipped.
        if cat in UTIL_CATS or (cat in ("utility", "goldenpath") and wcat):
            return "util"
        return None

    def equipped_tiers(self):
        """Return {weapon_cat: [(class_t, tier)]} for weapons on soldiers who can deploy, tiers taken from INV."""
        tier = {}
        cat = {}
        for i in self.recs("INV"):
            tier.setdefault(i.get("item_t"), xr.ints(i.get("tier"), None))
            cat.setdefault(i.get("item_t"), i.get("weapon_cat"))
        out = {}
        for s, sub in self.soldiers():
            if s.get("can_deploy") != "1":
                continue
            for it in sub.get("S_ITEM", []):
                t = it.get("item_t")
                if it.get("slot") in ("eInvSlot_PrimaryWeapon", "eInvSlot_SecondaryWeapon") and tier.get(t) is not None:
                    out.setdefault(cat.get(t), []).append((s.get("class_t"), tier[t]))
        return out

    def better(self, i, equipped):
        """Return True when weapon i is modified, or above the tier some deployable soldier now uses in its category.

        Only soldiers of the classes that may equip it (INV.classes_t, the game's IsWeaponAllowedByClass)
        are compared; a weapon no barracks class may equip, or one that is not a primary or secondary
        weapon (no classes_t), is left out. Equipped tiers come from INV rows of the same template;
        weapons not in storage are not compared.
        """
        if not i.get("classes_t"):
            return False
        if i.get("modified") == "1":
            return True
        classes = set(i.use("classes_t").split(","))
        mine = xr.ints(i.get("tier"))
        return any(t < mine for c, t in equipped.get(i.get("weapon_cat"), []) if c in classes)

    def inv_lines(self):
        kinds = {k: [] for k in INV_KINDS}
        equipped = None
        for i in self.recs("INV"):
            if i.get("tle_lock"):
                continue
            kind = self.inv_kind(i)
            if kind is None or (i.get("infinite") == "1" and kind != "weapon"):
                continue
            if kind == "weapon":
                if equipped is None:
                    equipped = self.equipped_tiers()
                if not self.better(i, equipped):
                    continue
                qty = 1 if i.get("infinite") == "1" else xr.ints(i.use("qty"), 1)
                text = _weapon(i) + (f"x{qty}" if qty > 1 else "") + f"(c={_inner(i.use('classes').split(','))})"
            else:
                name = _pcs_name(i.use("item")) if kind == "pcs" else i.use("item")
                text = f"{_nm(name)}x{xr.ints(i.use('qty'), 1)}"
            kinds[kind].append(text)
        return [self.line("SF_INV").add("kind", k).add("items", v).text() for k, v in kinds.items() if v]

    # --- report ----------------------------------------------------------------------------------
    def body(self):
        picked, why = self.pick_mission()
        if picked is None:
            return self.mission_error(why)
        m, sub = picked
        mid = m.get("id")
        out = [self.mission_line(m, sub)] + self.enemy_line(mid, sub) + self.chosen_lines(sub)
        full = self.pick_full()
        pairs, here = self.ready_pairs()
        full_ids = {s.get("id") for s, _ in full}
        rows = []
        for s, sub_s in full:
            rows += self.full_lines(s, sub_s, pairs, here)
        for s, sub_s in self.soldiers():
            if s.get("id") not in full_ids and s.get("can_deploy") == "1":
                rows.append(self.summary_line(s, sub_s, full_ids, pairs, here))
        return self.notes + out + rows + self.hold_lines(full_ids) + self.inv_lines()


def sortie_text(log_path=None, visibility="player", mission=None, who=None) -> str:
    """Return the sortie report for the selected (or given) mission over the latest export."""
    return xr.run(Sortie, log_path, visibility, mission=mission, who=who)


if __name__ == "__main__":
    import sys
    print(sortie_text(sys.argv[1] if len(sys.argv) > 1 else None,
                      sys.argv[2] if len(sys.argv) > 2 else "player",
                      sys.argv[3] if len(sys.argv) > 3 else None,
                      sys.argv[4] if len(sys.argv) > 4 else None), end="")
