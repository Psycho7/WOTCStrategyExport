"""Planning report (FORMAT.md, 规划/需求): what the remaining one-time projects still need, against stock.

Answers, before choosing research, what to build, or selling at the black market:
- how much of each material all remaining one-time projects still need, against stock
  (what is short, what is left over and what the black market pays for it);
- what each remaining project is blocked on.

Sources: the projects section (PJ, PJ_ALT, PJ_REPEAT) plus GTS_UNLOCK for the
Guerrilla Tactics School, RESOURCES and INV for stock, BM_SELL for black-market prices.
Repeatable things (PJ_REPEAT) are listed with their unit cost and never summed into the need.

Records:
- PL_SUM: remaining one-time projects by kind.
- PL_FLOW: supplies and intel. They are spent on much more than projects and supplies come in every
  month, so the line gives need and stock but no difference.
- PL_NEED: one line per material a remaining one-time project costs: need, have, left (have - need).
- PL_SELL: what the black market buys: materials left over after the need, other items, unpriced items.
  The summary lists only what a listed project costs or requires; the rest only counts into the sums.
- PL_BLOCK: projects not meeting their requirements, grouped by what is unmet; projects that meet
  them but cost more than the stock.
- With kind: PL_PJ per project of that kind (PL_ALT for alternative requirement sets), PL_REPEAT, or
  every PL_SELL line (kind=sell).
Amounts are written as the game's cost text: cost=150 补给,10 外星合金.
Display names and rank names come only from the export (the name lists next to the PJ template lists,
RULES.rank_names); values never fall back to template names (NO_NAME when the export has no name).
Lines holding computed values (need sums against stock, what is short or left to sell, prerequisite
chains) carry est=1. Facts and values computed by fixed rules only; what to keep or sell is the
reader's decision.
"""
import xse_query as xq
import xse_report as xr

KINDS = ("lab", "shadow", "pg", "schematic", "facility", "upgrade", "gts", "repeat", "sell")
FLOW = ("Supplies", "Intel")      # spent on much more than projects; never "left over"
CATEGORY_ORDER = ("tech", "item", "equip", "facility", "upgrade", "objective", "science", "engineering",
                  "rank", "class", "special")
NO_NAME = "(无显示名)"   # written where the export has no display name; template names are never shown
BASIS = "已列项目"        # what sell= counts against: only the remaining one-time projects listed here


def _split(s):
    return [p for p in (s or "").split(",") if p]


# Keys whose values the report computes (sums against stock, prerequisite chains): their lines get est=1.
COMPUTED = ("short", "next", "wait", "steps")


def _done(b):
    """Return the line text, with est=1 when it holds a computed value."""
    if any(p.split("=", 1)[0] in COMPUTED for p in b.parts[1:]):
        b.est()
    return b.text()


class Planning(xr.Report):
    NAME = "planning"
    VERSION = 1

    def __init__(self, log, ex, visibility="player", kind=None):
        super().__init__(log, ex, visibility)
        if kind is not None and kind not in KINDS:
            raise xq.XseError(f"planning: kind must be one of {', '.join(KINDS)}, not '{kind}'")
        self.kind = kind
        self.has_projects = "projects" in ex.sections
        self.pj = self.recs("PJ")
        self.alts = {}
        for a in self.recs("PJ_ALT"):
            self.alts.setdefault(a.get("pj_t"), []).append(a)
        self.repeat = self.recs("PJ_REPEAT")
        self.by_t = {p.get("pj_t"): p for p in self.pj}
        self.names = self._names()
        self.have = self._stock()
        self.done = {r.get("tech_t") for r in self.recs("R_DONE")}
        self.running = ({r.get("tech_t") for r in self.recs("R_PROJECT")}
                        | {r.get("tech_t") for r in self.recs("PG_QUEUE")})
        self.built = {r.get("facility_t") for r in self.recs("ROOM")
                      if r.get("state") in ("facility", "core") and r.get("facility_t")}
        self.installed = {r.get("upgrade_t") for r in self.recs("R_UPGRADE")
                          if r.get("status") in ("installed", "building")}
        self._chain = {}

    # --- lookups ---------------------------------------------------------------------------------
    def _names(self):
        """Map template names to display names, only from the export: every record that carries both,
        and the name lists the projects records carry next to their template lists (same order)."""
        names = {}

        def put(t, n):
            if t and n and t not in names:
                names[t] = n

        pairs = (("PJ", "pj_t", "pj"), ("PJ_REPEAT", "pj_t", "pj"), ("PJ", "fac_t", "fac"), ("R_DONE", "tech_t", "tech"),
                 ("R_AVAIL", "tech_t", "tech"), ("PG_AVAIL", "tech_t", "tech"), ("R_PROJECT", "tech_t", "tech"),
                 ("PG_QUEUE", "tech_t", "tech"), ("INV", "item_t", "item"), ("BM_SELL", "item_t", "item"),
                 ("BUILD", "item_t", "item"), ("FAC_BUILD", "facility_t", "facility"),
                 ("ROOM", "facility_t", "facility"), ("R_UPGRADE", "upgrade_t", "upgrade"),
                 ("GTS_UNLOCK", "unlock_t", "unlock"), ("SOLDIER", "class_t", "class"))
        for rtype, tk, nk in pairs:
            for r in self.recs(rtype):
                put(r.get(tk), r.get(nk))
        lists = {"PJ": ("req_tech", "req_item", "req_item_alt", "req_equip", "req_fac", "req_upg", "req_obj",
                        "req_class"),
                 "PJ_ALT": ("req_tech", "req_item"), "GTS_UNLOCK": ("classes",), "INV": ("classes", "upgrades")}
        for rtype, keys in lists.items():
            for r in self.recs(rtype):
                for k in keys:
                    self._put_list(put, _split(r.get(k + "_t")), (r.get(k) or "").split(","))
        for rtype in ("PJ", "PJ_REPEAT"):
            for r in self.recs(rtype):
                self._put_list(put, list(self.costs(r)), (r.get("cost_n") or "").split(","))
        for r in self.pj:
            qty = [q.rsplit(":", 1)[0] for q in (r.get("req_qty") or "").split(",")]
            self._put_list(put, list(xr.cost_parts(r.get("req_qty_t"))), qty)
        return names

    @staticmethod
    def _put_list(put, templates, display):
        """Pair a template list with its display-name list; a list that does not line up is skipped."""
        if templates and len(templates) == len(display):
            for t, n in zip(templates, display):
                put(t, n)

    def name(self, t):
        """Return the display name from the export; never the template name (NO_NAME when there is none)."""
        return self.names.get(t) or NO_NAME

    def _stock(self):
        """Return {cost template: stock}: RESOURCES for resources, else the INV quantity."""
        have = {}
        for r in self.recs("INV"):
            q = r.get("qty")
            if q and q.isdigit():
                have[r.get("item_t")] = have.get(r.get("item_t"), 0) + int(q)
        res = self.one("RESOURCES")
        if res:
            for t, key in xr.RESOURCE_KEYS.items():
                if res.get(key) is not None:
                    have[t] = xr.ints(res.use(key))
        return have

    def costs(self, r):
        return xr.cost_parts(r.get("cost_t"))

    def fmt(self, d):
        """Return amounts as the game's cost text: '150 补给,10 外星合金'."""
        return xr.fmt_costs(d, self.name)

    def short(self, cost):
        return {k: v - self.have.get(k, 0) for k, v in cost.items() if v > self.have.get(k, 0)}

    def gts(self):
        """Return GTS unlocks not bought yet as (unlock fields, cost dict)."""
        return [(u, xr.cost_parts(u.get("cost_t"))) for u in self.recs("GTS_UNLOCK") if u.get("purchased") != "1"]

    def one_time(self):
        """Return (kind, pj_t, cost dict) for every remaining one-time project, GTS included."""
        out = [(p.get("kind"), p.get("pj_t"), self.costs(p)) for p in self.pj]
        out += [("gts", u.get("unlock_t"), c) for u, c in self.gts()]
        return out

    # --- requirements -----------------------------------------------------------------------------
    def pending_tech(self, t):
        """True when tech t still has to be researched: a remaining project or one in progress."""
        return t in self.by_t or t in self.running

    def unmet_techs(self, p):
        reqs = _split(p.get("req_tech_t"))
        pend = [t for t in reqs if self.pending_tech(t)]
        return pend or [t for t in reqs if t not in self.done]

    def chain(self, t, seen=()):
        """Return (steps, next, wait) for researching tech t: how many research projects still to finish
        on the longest prerequisite chain (t included), the ones at the chain heads that can be started,
        and the ones at the heads already in progress."""
        if t in self._chain:
            return self._chain[t]
        if t in self.running:
            res = (1, set(), {t})
        elif t not in self.by_t or t in seen:
            res = (1, {t}, set())
        else:
            p = self.by_t[t]
            sub = [self.chain(u, seen + (t,)) for u in self.unmet_techs(p)] if "tech" in self.unmet(p) else []
            if not sub:
                res = (1, {t}, set())
            else:
                res = (1 + max(s for s, _, _ in sub), set().union(*(n for _, n, _ in sub)),
                       set().union(*(w for _, _, w in sub)))
        self._chain[t] = res
        return res

    def unmet(self, p):
        return _split(p.use("unmet")) if p.get("meets_req") == "0" else []

    def blockers(self, p, cat):
        """Return display names of what is unmet in category cat for project p."""
        if cat == "tech":
            return [self.name(t) for t in self.unmet_techs(p)]
        if cat == "item":
            # The game says unmet but stock looks enough (an item may be reserved): list every required item.
            return self._item_blockers(p) or [self.name(t) for t in _split(p.get("req_item_t"))
                                              + _split(p.get("req_item_alt_t")) + list(xr.cost_parts(p.get("req_qty_t")))]
        return self._other_blockers(p, cat)

    def _item_blockers(self, p):
        """Return the required items not in stock: missing items, an any-one set with none held, short quantities."""
        out = [self.name(t) for t in _split(p.get("req_item_t")) if not self.have.get(t)]
        alt = _split(p.get("req_item_alt_t"))
        if alt and not any(self.have.get(t) for t in alt):
            out.append("/".join(self.name(t) for t in alt))
        for t, q in xr.cost_parts(p.get("req_qty_t")).items():
            if self.have.get(t, 0) < q:
                out.append(f"{self.have.get(t, 0)}/{q} {self.name(t)}")
        return out

    def _other_blockers(self, p, cat):
        if cat == "equip":
            items = [self.name(t) for t in _split(p.get("req_equip_t"))]
            return ["/".join(items)] if p.get("equip_any") == "1" and items else items
        if cat == "facility":
            reqs = _split(p.get("req_fac_t"))
            return [self.name(t) for t in [t for t in reqs if t not in self.built] or reqs]
        if cat == "upgrade":
            reqs = _split(p.get("req_upg_t"))
            return [self.name(t) for t in [t for t in reqs if t not in self.installed] or reqs]
        if cat == "objective":
            return [self.name(t) for t in _split(p.get("req_obj_t"))]
        if cat == "science":
            return [f"科研{p.get('req_sci')}"] if p.get("req_sci") else []
        if cat == "engineering":
            return [f"工程{p.get('req_eng')}"] if p.get("req_eng") else []
        if cat == "rank":
            return [self.rank(p.get("req_rank"))] if p.get("req_rank") else []
        if cat == "class":
            return [self.name(t) for t in _split(p.get("req_class_t"))]
        if cat == "special":
            # The game shows no text for a special requirement: its function name is all the export has.
            return [p.use("special_fn")] if p.get("special_fn") else []
        return []

    def rank(self, n):
        """Return '军衔少校' with the game's rank name (RULES.rank_names), else the number: '军衔6'."""
        rules = self.one("RULES")
        names = rules.use("rank_names").split(",") if rules and rules.get("rank_names") else []
        i = xr.ints(n, -1)
        return f"军衔{names[i]}" if 0 <= i < len(names) and names[i] else f"军衔{n}"

    def item_reqs(self):
        """Return {item template: [project display names]} for items a remaining project requires to hold."""
        out = {}
        for p in self.pj:
            ts = (_split(p.get("req_item_t")) + _split(p.get("req_item_alt_t")) + _split(p.get("req_equip_t"))
                  + list(xr.cost_parts(p.get("req_qty_t"))))
            for t in dict.fromkeys(ts):
                out.setdefault(t, []).append(p.get("pj"))
        return out

    # --- default summary ---------------------------------------------------------------------------
    def needs(self, projects):
        """Return (need, need_by, rep): {template: amount} all projects cost, the same by kind, and
        {template: [repeatable project names]} for repeatables that also cost it."""
        need, need_by = {}, {}
        for kind, _, cost in projects:
            for t, q in cost.items():
                need[t] = need.get(t, 0) + q
                need_by.setdefault(t, {})
                need_by[t][kind] = need_by[t].get(kind, 0) + q
        rep = {}
        for r in self.repeat:
            for t, q in self.costs(r).items():
                rep.setdefault(t, []).append(r.get("pj"))
        return need, need_by, rep

    def summary(self):
        out = []
        projects = self.one_time()
        if projects or self.repeat:
            by = {}
            for kind, _, _ in projects:
                by[kind] = by.get(kind, 0) + 1
            out.append(self.line("PL_SUM").add("cnt", len(projects))
                       .add("by", [f"{k}:{v}" for k, v in by.items()])
                       .add("repeat_cnt", len(self.repeat)).text())
        need, need_by, rep = self.needs(projects)
        prices = {b.get("item_t"): b for b in self.recs("BM_SELL")}
        res = self.one("RESOURCES") or {}
        for t in FLOW:
            if t not in need:
                continue
            b = self.line("PL_FLOW").add("t", t).add("n", self.name(t)).add("need", need[t])
            b.add("have", self.have.get(t)).add("monthly", res.use("monthly_supplies", None) if t == "Supplies" and res else None)
            out.append(b.add("by", [f"{k}:{v}" for k, v in need_by[t].items()]).est().text())
        rows = [t for t in need if t not in FLOW]
        rows.sort(key=lambda t: (self.have.get(t, 0) - need[t], t))
        for t in rows:
            # n only when some record gives the display name (a corpse not in stock has none).
            b = self.line("PL_NEED").add("t", t).add("n", self.names.get(t)).add("need", need[t])
            b.add("have", self.have.get(t, 0)).add("left", self.have.get(t, 0) - need[t])   # diff= is difficulty
            b.add("by", [f"{k}:{v}" for k, v in need_by[t].items()])
            if t in prices and prices[t].get("price"):
                b.add("price", prices[t].use("price"))
            out.append(b.add("rep", rep.get(t)).est().text())
        sell, folded = self.sell(need, rep, full=False)
        if folded:
            out.insert(0, "# PL_SELL lists only what a listed project costs or requires; planning kind=sell lists "
                          "every item the black market buys")
        out += sell
        out += self.block()
        return out

    def is_material(self, t, inv_cat):
        return (t in xr.RESOURCE_KEYS or inv_cat.get(t) == "Resource"
                or any(t in self.costs(p) for p in self.pj) or any(t in self.costs(r) for r in self.repeat))

    def sell(self, need, rep, full=True):
        """Return the PL_SELL lines and whether lines were folded.

        full=False (the default summary) lists only what a listed one-time project costs or requires to hold:
        other materials and items only count into the kind=sum and kind=other lines; kind=sell lists them all.
        """
        sells = self.recs("BM_SELL")
        if not sells:
            bm = self.one("BLACK_MARKET")
            return [self.line("PL_SELL").add("bm", bm.use("state") if bm else "missing").text()], False
        inv_cat = {r.get("item_t"): r.get("cat") for r in self.recs("INV")}
        held = self.item_reqs()
        out, other, pending, total, n_mat, n_other, other_val = [], [], [], 0, 0, 0, 0
        for s in sells:
            t, qty = s.get("item_t"), xr.ints(s.use("qty"))
            if s.get("price_pending") == "1" or not s.get("price"):
                s.use("price_pending")
                pending.append(f"{s.use('item')}x{qty}")
                continue
            price, batch = xr.ints(s.use("price")), max(1, xr.ints(s.use("batch", "1"), 1))
            if not self.is_material(t, inv_cat):
                n_other += 1
                other_val += price * qty // batch
                if full or t in held:
                    b = f"{s.use('item')}x{qty}({price} 补给" + (f"/{batch}" if batch > 1 else "") + ")"
                    other.append(b + ("(要求)" if t in held else ""))
                continue
            left = qty - need.get(t, 0)
            if left <= 0:
                continue
            n_mat += 1
            total += price * left // batch     # TradingPostTransaction: price x quantity / batch, rounded down
            if not (full or need.get(t, 0) > 0 or t in held):
                continue
            b = self.line("PL_SELL").add("t", t).add("n", s.use("item"))
            b.add("sell", left).add("basis", BASIS).add("price", price).add("batch", batch if batch > 1 else None)
            out.append(b.add("rep", rep.get(t)).add("req_by", held.get(t)).est().text())
        folded = len(out) < n_mat or len(other) < n_other
        if n_mat:   # cnt: how many materials the sum covers, when some of them have no line.
            b = self.line("PL_SELL").add("kind", "sum").add("cnt", n_mat if len(out) < n_mat else None)
            out.append(b.add("val", total).add("basis", BASIS).est().text())
        if other and len(other) == n_other:
            out.append(self.line("PL_SELL").add("kind", "other").add("items", other).text())
        elif n_other:   # Folded: the count and their total value; kind=sell lists them.
            out.append(self.line("PL_SELL").add("kind", "other").add("cnt", n_other).add("val", other_val)
                       .add("items", other).est().text())
        if pending:
            out.append(self.line("PL_SELL").add("kind", "unpriced").add("items", pending).text())
        return out, folded

    def block(self):
        out = []
        cats = {}
        for p in self.pj:
            for c in self.unmet(p):
                cats.setdefault(c, []).append(p)
        for c in sorted(cats, key=lambda c: CATEGORY_ORDER.index(c) if c in CATEGORY_ORDER else 99):
            ps = cats[c]
            b = self.line("PL_BLOCK").add("why", c).add("cnt", len(ps))
            if c == "tech":
                # Same split as PL_PJ: next can start now, wait is already in progress.
                heads = {"next": {}, "wait": {}}
                for p in ps:
                    for t in self.unmet_techs(p):
                        _, nxt, wait = self.chain(t)
                        for key, hs in (("next", nxt), ("wait", wait)):
                            for h in hs:
                                heads[key].setdefault(h, set()).add(p.get("pj_t"))
                for key, hs in heads.items():
                    order = sorted(hs, key=lambda h: (-len(hs[h]), h))
                    b.add(key, [f"{self.name(h)}:{len(hs[h])}" for h in order])
            else:
                counts = {}
                for p in ps:
                    for r in self.blockers(p, c):
                        counts[r] = counts.get(r, 0) + 1
                b.add("req", [f"{r}:{n}" for r, n in sorted(counts.items(), key=lambda x: -x[1])])
                if c == "special":
                    b.add("projects", [p.get("pj") or NO_NAME for p in ps])
            out.append(_done(b))
        short_by, cnt = {}, 0
        for p in self.pj:
            if p.get("meets_req") != "1":
                continue
            s = self.short(self.costs(p))
            if s:
                cnt += 1
                for t in s:
                    short_by[t] = short_by.get(t, 0) + 1
        if cnt:   # by= is how many of those projects each material is short for (short= elsewhere is an amount).
            out.append(self.line("PL_BLOCK").add("why", "cost").add("cnt", cnt)
                       .add("by", [f"{self.name(t)}:{n}" for t, n in short_by.items()]).est().text())
        return out

    # --- detail by kind ----------------------------------------------------------------------------
    def detail(self):
        if self.kind == "gts":
            out = []
            for u, cost in self.gts():
                b = self.line("PL_PJ").add("t", u.get("unlock_t")).add("n", u.use("unlock"))
                b.add("cost", self.fmt(cost)).add("short", self.fmt(self.short(cost)))
                b.add("req", u.use("req", None)).add("c", [self.name(c) for c in _split(u.get("classes_t"))])
                out.append(_done(b))
            return out or [self.line("PL_PJ").add("cnt", 0).text()]
        if self.kind == "repeat":
            out = []
            for r in self.repeat:
                cost = self.costs(r)
                b = self.line("PL_REPEAT").add("kind", r.use("kind")).add("t", r.get("pj_t")).add("n", r.use("pj"))
                b.add("cost", self.fmt(cost)).add("short", self.fmt(self.short(cost)))
                b.add("meets_req", 0 if r.get("meets_req") == "0" else None)
                b.add("visible", 0 if r.use("visible") == "0" else None)
                out.append(_done(b))
            return out or [self.line("PL_REPEAT").add("cnt", 0).text()]
        if self.kind == "sell":   # Every PL_SELL line; the default summary lists only what a project needs.
            need, _, rep = self.needs(self.one_time())
            out, _ = self.sell(need, rep)
            return out or [self.line("PL_SELL").add("cnt", 0).text()]
        ps = [p for p in self.pj if p.get("kind") == self.kind]
        ps.sort(key=lambda p: p.get("meets_req") != "1")
        out = []
        for p in ps:
            cost = self.costs(p)
            b = self.line("PL_PJ").add("t", p.get("pj_t")).add("n", p.use("pj"))
            b.add("cost", self.fmt(cost)).add("short", self.fmt(self.short(cost)))
            unmet = self.unmet(p)
            b.add("unmet", unmet)
            if p.get("meets_req") == "0" and not unmet:
                b.add("meets_req", 0)
            reqs = [r for c in unmet for r in self.blockers(p, c)]
            b.add("req", list(dict.fromkeys(reqs)))
            if "tech" in unmet:
                chains = [self.chain(t) for t in self.unmet_techs(p)]
                if chains:
                    b.add("next", sorted(self.name(t) for t in set().union(*(n for _, n, _ in chains))))
                    b.add("wait", sorted(self.name(t) for t in set().union(*(w for _, _, w in chains))))
                    b.add("steps", max(s for s, _, _ in chains))
            if p.get("kind") == "upgrade" and p.get("fac_t"):
                # facility=, not fac= (covert uses fac= for the faction).
                b.add("facility", self.name(p.get("fac_t")))
                b.add("facility_built", 0 if p.get("fac_built") == "0" else None)
            b.add("autopsy", 1 if p.get("autopsy") == "1" else None).add("inspired", 1 if p.get("inspired") == "1" else None)
            b.add("visible", 0 if p.use("visible") == "0" else None)
            out.append(_done(b))
            for a in self.alts.get(p.get("pj_t"), []):
                ab = self.line("PL_ALT").add("t", p.get("pj_t")).add("i", a.get("i"))
                ab.add("tech", [self.name(t) for t in _split(a.get("req_tech_t"))])
                ab.add("item", [self.name(t) for t in _split(a.get("req_item_t"))])
                ab.add("meets", a.use("meets"))
                out.append(ab.text())
        return out or [self.line("PL_PJ").add("kind", self.kind).add("cnt", 0).text()]

    def body(self):
        if not self.has_projects:   # Every export writes the section (FORMAT.md 段和计数): this one is cut short.
            return ["# error: this export has no projects section; export again (leave and reopen a screen)"]
        return self.detail() if self.kind else self.summary()


def planning_text(log_path=None, visibility="player", kind=None) -> str:
    """Return the planning report for the latest export (FORMAT.md, 规划/需求)."""
    return xr.run(Planning, log_path, visibility, kind=kind)
