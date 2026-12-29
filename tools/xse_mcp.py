# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2,<3"]
# ///
"""Local stdio MCP server for WOTCStrategyExport.

Exposes the status, get, soldier, roster, briefing, and explain commands from xse_query.py,
and the report tools sortie, timeline, covert, guerrilla, planning, and changes.
Run with uv, which installs the dependency on first use:
    uv run tools/xse_mcp.py

Log lookup matches xse_query.py: $XSE_LOG_DIR/Launch.log, or the Documents folder if unset.
Never print to stdout because it carries the MCP protocol; write logs to stderr.
"""
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xse_query as xq  # noqa: E402

try:
    SECTIONS = ", ".join(xq.load_spec().get("sections", {}))
except xq.XseError:  # Let the server start; each tool reports the broken spec when called.
    SECTIONS = "see FORMAT.md, 段和计数"
READ_ONLY = ToolAnnotations(read_only_hint=True)

mcp = MCPServer(
    "xse",
    instructions=(
        "Read XCOM 2: War of the Chosen strategy-layer state from the latest export that the "
        "WOTCStrategyExport mod wrote to Launch.log. "
        "Call status first to check how old the export is. "
        "Lines starting with # are notes from the tools. "
        "Errors the tools detect come back as plain text: one line starting with '# error:'. "
        "For example, an export in a different format version than these tools read gives such a "
        "line, and it says what to do. "
        "Every result except explain names the export it came from, with seq, date, and screen. "
        "That line comes first, except in status, which starts with source= and old_process=. "
        "When Launch.log has no complete export, the tools read a backup log and add a # note on top. "
        "Output lines use RECORD|field=value|... format. "
        "Call explain with a record or field name, such as M_ENEMIES, M_ENEMIES.cached_fl, or "
        "in_squad, to read the matching part of the format documentation. "
        "Call briefing to gather the facts for most strategic questions in one call; its header "
        "also shows how old the export is. "
        "Call roster to list soldiers one line each. "
        "For one decision, call the report tool made for it: sortie (whom to bring and with what), "
        "timeline (what is idle and what happens until the month end, the Avatar Project, the Chosen), "
        "covert (covert actions before the month-end refresh), guerrilla (which guerrilla op to take), "
        "planning (remaining project needs against stock, what to sell). "
        "To see what is different since the last mission or an earlier export, call changes. Each gives only the facts "
        "that decision needs."
    ),
)


Visibility = Annotated[
    Literal["player", "all", "spoiler"],
    Field(description="Controls spoiler visibility. "
                      "player (default): only what the player can know in the game. "
                      "all: also return spoilers, inside their records. "
                      "The last lines name the spoiler fields and records shown. "
                      "spoiler: only spoilers. A record with spoiler fields keeps those fields, the id "
                      "fields that place it, and template names (*_t). A record that is wholly a spoiler "
                      "comes back complete. "
                      "Ask for spoilers only when the player wants them."),
]


def _run(fn, **kwargs) -> str:
    try:
        return fn(**kwargs)
    except xq.XseError as e:
        return f"# error: {e}"


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def status() -> str:
    """Return which export is the latest and whether it may be out of date.

    Shows seq, load, date, screen, trigger, and campaign.
    Shows when the export was written in real-world time, and how long ago.
    Says whether the export came from an earlier game process.
    Shows the last SKIP or PHASE line logged after the export.
    That line tells whether the export may be out of date.
    """
    return _run(xq.status_text)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def get(
    sections: Annotated[list[str], Field(description=f"Section names, or 'all'. Sections: {SECTIONS}")],
    full: Annotated[bool, Field(description="Include fields and records omitted by default: summary, "
                                            "desc, infinite inventory items, and completed research.")] = False,
    visibility: Visibility = "player",
    ids: Annotated[list[str] | None, Field(description="Return only matching main records, each with all of "
                                                       "its sub-records. They come back as with full=true; "
                                                       "visibility still applies. A main record matches on an "
                                                       "id field (id or *_id, such as a MISSION id) or a "
                                                       "template name (*_t). A main record also matches when "
                                                       "one of its sub-records has the value as a template "
                                                       "name, such as M_CHOSEN chosen_t under a MISSION. The "
                                                       "sub-record field that names its main record also "
                                                       "counts, such as M_ENEMIES id. Other sub-record id "
                                                       "fields do not count, such as S_BOND mate_id. Only "
                                                       "fields that the chosen visibility shows can match. "
                                                       "Plain ids apply to every "
                                                       "requested section. 'SECTION:ID', such as "
                                                       "'build_items:SniperRifle_MG_Schematic', applies only "
                                                       "to that section. Any section with no id applied to it "
                                                       "is returned whole.")] = None,
) -> str:
    """Return selected sections from the latest export.

    Each main record is followed by the sub-records attached under it.
    A soldier's abilities are merged into one S_ABILS line.
    The last lines report what was omitted and which fields the game UI does not show.
    """
    return _run(xq.get_text, sections=sections, full=full, full_hint="full=true", visibility=visibility,
                ids=ids)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def soldier(
    who: Annotated[str, Field(description="Soldier id, name, nickname, or part of a name or nickname; "
                                          "close spellings are tried last. Pass 'squad' to get every "
                                          "soldier with in_squad=1. Outside the squad select screen, "
                                          "in_squad=1 means soldiers from the last squad who can still "
                                          "go on missions.")],
    visibility: Visibility = "player",
) -> str:
    """Return one soldier or the squad with stats, abilities, equipment, traits, and bonds together.

    The first lines show how the name was matched. If several soldiers match, only a list of them
    is returned so you can ask again by id.
    """
    return _run(xq.soldier_text, who=who, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def roster(
    top: Annotated[int, Field(description="Number of soldiers in roster order to include in the main "
                                          "force (ROSTER_MAIN); the rest are ROSTER_REST.", ge=0)] = 20,
    visibility: Annotated[Literal["player", "all"],
                          Field(description="player (default): only what the player can know. "
                                            "all: also use spoilers. The last lines name the spoiler "
                                            "fields used.")] = "player",
) -> str:
    """Return barracks soldiers, one line each, sorted by rank (highest first), then id.

    Every line has id, name, rank, and class, plus nick when the soldier has a nickname.
    - The first `top` soldiers add main-force planning fields: status and recovery days,
      mental state, will, combat intelligence, AP, chips, primary weapon and its upgrade slots,
      armor, and bond.
    - The other soldiers add only combat intelligence, will, status, and mental state.

    Captured soldiers are left out. A # line lists their ids.
    Facts only. Call explain with ROSTER_MAIN for the field definitions.
    """
    return _run(xq.roster_text, top=top, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def briefing(
    top: Annotated[int, Field(description="Number of soldiers in roster order treated as the main "
                                          "force, using the same rule as roster. Only the count of "
                                          "open chip slots (B_PCS) uses it.", ge=0)] = 20,
    visibility: Annotated[Literal["player", "all"],
                          Field(description="player (default): computed only from what the player can "
                                            "know. all: also use spoilers; lines using them carry "
                                            "spoiler=1.")] = "player",
) -> str:
    """Return a strategic briefing of the latest export in one call.

    Covers:
    - resources and a timeline sorted by hours;
    - idle capacity: no lab research running, an idle proving ground, no covert action running,
      idle engineers, and empty staff slots;
    - every mission, covert actions (blocked ones in one line), contacts, and the cheapest contact
      path to each locked doom source;
    - scan sites and the black market;
    - the Avatar Project, the Chosen (knowledge level and month-end +4), dark events with how long
      they last, and resistance orders;
    - schematics (unaffordable ones in one line), the gear soldiers carry, and GTS;
    - squad size and readiness, soldiers who cannot deploy, promotions, bonds, and psi lab;
    - weapon upgrades and chips: one count line each for idle ones in storage and open slots
      (details in sortie, roster or get).

    Reports only facts and values computed by game rules, with no advice or priorities.
    A line has est=1 when the tool estimated a value by game rules because the export lacks it.
    B_MISSING lines name what the export lacks.
    Records start with B_*; call explain with names such as B_DOOM_SRC for details.
    """
    return _run(xq.briefing_text, top=top, visibility=visibility)


ReportVisibility = Annotated[
    Literal["player", "all"],
    Field(description="player (default): only what the player can know. all: also use spoilers; lines "
                      "using them carry spoiler=1, and the last lines name the spoiler fields used."),
]


def _report(name, **kwargs) -> str:
    return _run(xq._report, name=name, **kwargs)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def sortie(
    mission: Annotated[str | None, Field(description="Mission id (MISSION.id). Default: the mission the "
                                                    "export has selected (BEGIN.selected_mission), which only "
                                                    "squad select and mission screen exports have.")] = None,
    who: Annotated[list[str] | None, Field(description="Soldiers to show in full: ids, full names, nicknames, "
                                                     "or parts of names. Default: the squad "
                                                     "(SOLDIER.in_squad=1).")] = None,
    visibility: ReportVisibility = "player",
) -> str:
    """Return what the squad select needs for one mission: whom to bring and with what.

    Covers:
    - the mission: name, source_t, region, difficulty, squad size, reward, negative sitreps with their effects;
    - the enemies as the shadow chamber shows them (display/template names), and the Chosen with
      knowledge, level, strengths and weaknesses (with their effects when it may appear), and its
      chance to appear;
    - two lines per soldier for the squad (or the soldiers in who): rank, class, combat intelligence,
      HP when not full, will, tired or shaken, aim, kills with promotion progress, abilities, negative
      traits, personal AP and how many perks it alone buys, bonds, and gear with upgrade, utility, and
      chip slot counts;
    - one short line for every other soldier who can deploy, with will, kills and bond;
    - who outside the squad holds a Chosen weapon or a weapon with upgrades;
    - storage for the loadout: ammo, grenades, utility items, heavy weapons, idle upgrades and chips,
      better or modified weapons with the classes that can use them, armor.
    Call again after changing the squad or loadout. Facts and values computed by game rules (est=1)
    only, no advice. Records start with SF_; call explain with names such as SF_INV.
    """
    return _report("sortie", mission=mission, who=who, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def timeline(
    facility: Annotated[str | None, Field(description="Mission id of an alien facility: add what "
                                                     "destroying it changes (TL_HIT).")] = None,
    visibility: ReportVisibility = "player",
) -> str:
    """Return what is idle now and what happens until the month end, the Avatar Project, and the Chosen.

    Covers resources; idle labs, proving ground, covert slot, engineers, and empty staff slots; events
    until the month end in order (research done, soldiers back from covert actions, injury and will
    recovery, the month end), with how many soldiers can deploy after each return; the Avatar Project
    with doom per source, how to reach locked sources, and the earliest days the meter can fill by the
    game's rules, with what fills it (≤ marks worst-case assumptions); each Chosen with knowledge now,
    at month end, and after one more capture, what it does this month, the hunt, the stronghold, and
    whether the rival faction's hero can deploy.
    Facts and values computed by game rules (est=1) only, no advice. Records start with TL_.
    """
    return _report("timeline", facility=facility, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def covert(visibility: ReportVisibility = "player") -> str:
    """Return which covert actions can run before the month-end refresh, and who can go.

    Only one covert action runs at a time; at the month-end refresh every faction drops its covert
    actions that have not started (golden-path ones, stays=1, remain). Without the Resistance Ring only
    one covert action can start per month.
    Covers the window (hours to the refresh, the running action, whether a new one can start, at most
    how many can still start, est=1; ambush_safe_h while the ambush safeguard runs, when no action
    can be ambushed); who fits each kind of staff slot, as the game lists them (CV_POOL); each action that can
    start (CV) with days, reward, risks and what raised them, cost slots (CV_COST) and staff slots
    (CV_SLOT); actions that cannot start and why (CV_BLOCK); the cost total against stock (CV_RES);
    levers only when usable now (CV_LEVER: an empty Ring engineer slot, Guardian Angels in hand).
    Facts only; it does not pick actions. Records start with CV_; call explain with names such as CV_SLOT.
    """
    return _report("covert", visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def guerrilla(
    top: Annotated[int, Field(description="Number of soldiers in roster order treated as the main force, "
                                          "as in roster. Only GU_CTX out and tired use it.", ge=0)] = 20,
    visibility: ReportVisibility = "player",
) -> str:
    """Return the facts for choosing among the guerrilla ops on the map.

    The guerrilla ops shown together exclude each other: taking one removes the others, and the dark
    events of the ops not taken go ahead (a fixed game rule, not repeated on each line).
    - GU_CTX: supplies, intel, the Avatar Project, soldiers able to deploy, main-force soldiers who
      cannot deploy with reason and time left (out), and those who can deploy but are tired (tired).
    - GU: one line per op: reward (unit rewards add how many soldiers of that class you have),
      difficulty, the dark event it blocks with its effect and how long it lasts (hidden events with
      their reveal cost), negative sitreps with their effects, and the Chosen of the region with its
      chance to appear.
    GU|cnt=0 means there is no guerrilla op on the map. Facts only, no advice.
    """
    return _report("guerrilla", top=top, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def planning(
    kind: Annotated[Literal["lab", "shadow", "pg", "schematic", "facility", "upgrade", "gts", "repeat", "sell"] | None,
                    Field(description="List every remaining project of this kind instead of the summary. "
                                      "repeat lists repeatable builds with unit costs; sell lists every item "
                                      "the black market buys.")] = None,
    visibility: ReportVisibility = "player",
) -> str:
    """Return what the remaining one-time projects still need, against stock, and what blocks them.

    Use before choosing research, what to build, or selling at the black market.
    Without kind:
    - PL_SUM: remaining one-time projects by kind (research, shadow chamber, proving ground,
      schematics, facilities, facility upgrades, GTS).
    - PL_NEED: per material: need, have, left (have - need; negative = short), black-market price, and the
      repeatable builds that also use it. Repeatables are never summed into need.
    - PL_SELL: what the black market buys: materials left over after the need, the supplies all of
      them would fetch (est=1), other sellable items, and unpriced items. Only what a listed project
      costs or requires has its own line; the rest is counted into the sums (kind=sell lists it).
    - PL_BLOCK: blocked projects grouped by the unmet requirement, with the research that can start
      next on the prerequisite chain, and projects blocked only by cost.
    Supplies and intel are not summed: both are also spent elsewhere, and supplies come in every month.
    With kind: one PL_PJ line per project of that kind (a last line names the repeatable projects of
    that kind, listed by kind=repeat), PL_REPEAT lines for kind=repeat, or every PL_SELL line for kind=sell.
    Lines with computed values (sums against stock, shortfalls, prerequisite chains) carry est=1.
    Facts only, no advice on what to keep or sell. Records start with PL_.
    """
    return _report("planning", kind=kind, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def changes(
    base: Annotated[str | None, Field(description="Export to compare from, as seq@date, such as "
                                                  "415@2035-11-17T19:41. Both are in the first line of every "
                                                  "report. seq restarts at 1 with every game process, so seq "
                                                  "alone is an error. Default: the last export before the last "
                                                  "tactical mission.")] = None,
) -> str:
    """Return what changed from an earlier export to the latest one: after a mission, or after some days.

    Call it once the player is back on the Avenger: exports made on the screens right after a mission can
    miss loot. The # base line names both exports and their screens.
    Covers only what differs: resources; Avatar Project progress in total and by source; soldiers newly wounded,
    tired or shaken, promoted, captured, new, or no longer on the list, and new negative traits; bonds that can
    now be formed or raised; missions that appeared or are gone; finished research, one-time proving ground
    projects, facilities, and covert actions; dark events; the Chosen; items gained and lost, counting storage
    and everything soldiers carry together, so moving gear is no change.
    Facts only: a cause is never guessed. A soldier who is gone may be dead or dismissed, a mission that is gone
    may be done or expired, a covert action that ended has no recorded outcome.
    CH_NONE: compared, nothing differs. CH_REFUSED: not compared, with why (no base, an earlier save was loaded,
    another campaign); base_ok is the earliest base that works now.
    "# warning" on top: a save was loaded in between, so the two exports may be on different branches.
    Only exports in the same log can be compared, not across a game restart. Records start with CH_.
    """
    return _report("changes", base=base)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def explain(
    names: Annotated[list[str], Field(description="Record types such as SOLDIER, fields such as "
                                                  "M_ENEMIES.cached_fl or a bare field name, or "
                                                  "section headings from the format documentation.")],
) -> str:
    """Return what the format documentation (FORMAT.md) says about the given records, fields, or sections.

    A record gives its table row. A field gives the sentences that name it.
    A section heading gives the whole section. Pointers to other sections may follow.
    """
    return _run(xq.explain_text, names=names)


if __name__ == "__main__":
    mcp.run()
