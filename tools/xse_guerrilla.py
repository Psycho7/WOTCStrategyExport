"""Guerrilla op choice report (FORMAT.md, 游击选择): which of the guerrilla ops on the map to take.

The guerrilla ops shown together (source MissionSource_GuerillaOp) exclude each other: taking one
removes the others, and the dark events of the ops not taken go ahead. The report gives, per op,
the reward, difficulty, the dark event it blocks with its effect and duration, negative sitreps with
their effects, and the Chosen;
and one context line with supplies, intel, the Avatar Project and the main-force soldiers who
cannot deploy, or can deploy but are tired. Facts only; which op to take is the reader's decision.

Records:
- GU_CTX: supplies, intel, doom (current/max), new_fac_w, lose_timer, deploy (can deploy, 疲惫 = of them
  tired), out (main force who cannot deploy, first-name#id(reason)), tired (main force who can deploy but
  are tired, first-name#id(time to recover)).
- GU: one line per guerrilla op.
- GU|cnt=0 when the export has no guerrilla op.
"""
import xse_report as xr

GUERRILLA_SOURCE = "MissionSource_GuerillaOp"


def _tired_time(reason):
    """Return a tired soldier's reason without the word 疲惫: 疲惫9d -> 9d, 灵能训练中2d/疲惫 -> 灵能训练中2d."""
    parts = []
    for p in reason.split("/"):
        p = p[len("疲惫"):] if p.startswith("疲惫") else p
        if p:
            parts.append(p)
    return "/".join(parts)


class Guerrilla(xr.Report):
    NAME = "guerrilla"
    VERSION = 2

    def __init__(self, log, ex, visibility="player", top=20):
        super().__init__(log, ex, visibility)
        self.top = max(0, int(top))

    # --- context ---------------------------------------------------------------------------------
    def context(self):
        b = self.line("GU_CTX")
        res = self.one("RESOURCES") or {}
        b.add("supplies", res.use("supplies", None) if res else None)
        b.add("intel", res.use("intel", None) if res else None)
        av = self.one("AVATAR")
        if av:
            b.add("doom", av.use("doom", None)).add("meter_hidden", av.use("meter_hidden", None))
            b.add("new_fac_w", av.use("new_facility_weeks", None)).add("lose_timer", av.use("lose_timer", None))
        if self.soldiers():
            ready, tired = xr.deploy_counts(self)
            b.add("deploy", xr.fmt_deploy(ready, tired))
        out, tired = [], []
        for s, _ in self.soldiers()[:self.top]:
            if s.get("can_deploy") == "1":
                if s.get("mental_t") == "eMentalState_Tired":   # Tired soldiers can deploy (CanGoOnMission).
                    why = _tired_time(xr.soldier_reason(self, s))
                    tired.append(xr.ref(s.use("name"), s.use("id")) + (f"({why})" if why else ""))
                continue
            s.use("can_deploy")
            why = xr.soldier_reason(self, s)
            out.append(xr.ref(s.use("name"), s.use("id")) + (f"({why})" if why else ""))
        b.add("out", out).add("tired", tired)
        return b.text() if len(b.parts) > 1 else None

    # --- one op ------------------------------------------------------------------------------------
    def secret_cost(self, de_id):
        """Return the reveal cost of the secret DARK_EVENT that M_DARKEVENT.de_id names, as the UI's cost text (20 情报)."""
        for d in self.recs("DARK_EVENT"):
            if d.get("de_id") == de_id and d.get("secret") == "1" and d.get("cost"):
                return d.use("cost").strip().replace(", ", ",")
        return None

    def duration(self, de_id):
        """Return how long the DARK_EVENT that M_DARKEVENT.de_id names lasts once active (xr.de_duration), or None."""
        for d in self.recs("DARK_EVENT"):
            if d.get("de_id") == de_id:
                return xr.de_duration(d)
        return None

    def class_count(self, rw):
        """Return '<class><count>' for a unit reward with a class (v13 M_REWARD), counting the barracks."""
        cls, cls_t = rw.use("class", None), rw.get("class_t")
        if not cls or cls_t in (None, "", "None"):
            return None
        rw.use("class_t")
        n = sum(1 for s, _ in self.soldiers() if s.get("class_t") == cls_t)
        return f"{cls}{n}"

    def op(self, m, sub):
        b = self.line("GU").add("id", m.use("id")).add("n", m.use("mission")).add("t", m.use("mission_t"))
        b.add("reg", m.use("region", None)).add("diff", m.use("difficulty", None))
        rewards = sub.get("M_REWARD", [])
        rw = m.use("reward", None) or ",".join(r.use("reward") for r in rewards if r.get("reward"))
        b.add("rw", rw)
        b.add("same_class", ",".join(c for c in (self.class_count(r) for r in rewards) if c))
        des = []
        for d in sub.get("M_DARKEVENT", []):
            name = d.use("de")
            if d.get("hidden") == "1":
                d.use("hidden")
                cost = self.secret_cost(d.get("de_id"))
                des.append(f"{name}(揭示{cost})" if cost else name)
            else:
                effect = (d.use("pre", None) or d.use("summary", None) or "").rstrip("。").strip()
                dur = self.duration(d.get("de_id"))
                effect += f"({dur})" if dur else ""
                des.append(f"{name}:{effect}" if effect else name)
        b.add("de", ";".join(des))
        b.add("sitrep", xr.sitreps(sub))
        for c in sub.get("M_CHOSEN", []):
            b.add("chosen", c.use("class", None) or c.use("chosen", None))
            b.add("appear", xr.appear(self, c.use("appear_pct", None))).add("spawns", c.use("spawns", None))
        if m.get("can_launch") == "0":
            b.add("can_launch", m.use("can_launch")).add("launch_block", m.use("launch_block", None))
        b.add("rank_limit", m.use("rank_limit", None))
        return b.text()

    def body(self):
        ops = [(m, sub) for m, sub in self.groups("missions") if m.get("source_t") == GUERRILLA_SOURCE]
        if not ops:
            return [self.line("GU").add("cnt", 0).text()]
        ctx = self.context()
        return ([ctx] if ctx else []) + [self.op(m, sub) for m, sub in ops]


def guerrilla_text(log_path=None, visibility="player", top=20) -> str:
    """Return the guerrilla op choice report over the latest export."""
    return xr.run(Guerrilla, log_path, visibility, top=top)


if __name__ == "__main__":
    import sys
    print(guerrilla_text(sys.argv[1] if len(sys.argv) > 1 else None,
                         sys.argv[2] if len(sys.argv) > 2 else "player"), end="")
