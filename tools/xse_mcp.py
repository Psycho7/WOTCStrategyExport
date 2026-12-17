# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2,<3"]
# ///
"""Local stdio MCP server for WOTCStrategyExport: the status / get / soldier / roster / briefing / explain commands of xse_query.py.

Run with uv, which installs the dependency on first use:
    uv run tools/xse_mcp.py
The log is found as in xse_query.py: $XSE_LOG_DIR/Launch.log, else the Documents folder.
stdout carries the protocol: never print to it; logging goes to stderr.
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
    SECTIONS = ", ".join(xq.load_spec(None)[0].get("sections", {}))
except xq.XseError:  # the tools report the broken spec when called; the server still starts
    SECTIONS = "see FORMAT.md, 段和计数"
READ_ONLY = ToolAnnotations(read_only_hint=True)

mcp = MCPServer(
    "xse",
    instructions=(
        "XCOM 2: War of the Chosen strategy-layer state, from the latest export the "
        "WOTCStrategyExport mod wrote to Launch.log. Call status first: it says how old the export "
        "is and whether the mod is older than these tools. Every result starts with the export it "
        "came from (seq, date, screen). Lines are RECORD|field=value|...; to learn what a record or "
        "field means, call explain with its name (M_ENEMIES, M_ENEMIES.cached_fl, in_squad), which "
        "returns the matching part of the format documentation. briefing gathers the facts of most "
        "strategic questions in one call (its header also says how old the export is); roster lists "
        "the soldiers one line each."
    ),
)


Visibility = Annotated[
    Literal["player", "all", "spoiler"],
    Field(description="player (default): only what the player can know in the game. all: also "
                      "spoilers, named in the last lines. spoiler: only the spoilers, with the id "
                      "fields that place them. Ask for spoilers only when the player wants them."),
]


def _run(fn, **kwargs) -> str:
    try:
        return fn(**kwargs)
    except xq.XseError as e:
        return f"# error: {e}"


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def status() -> str:
    """Which export is the latest (seq, load, date, screen, trigger, campaign), when it was written
    in real time, whether it comes from an earlier game process, whether its format is older than
    these tools (and what it lacks), and the last SKIP or PHASE line logged after it, which tells
    whether the export may be out of date."""
    return _run(xq.status_text)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def get(
    sections: Annotated[list[str], Field(description=f"Section names, or 'all'. Sections: {SECTIONS}")],
    full: Annotated[bool, Field(description="Also return what is omitted by default: summary and desc "
                                            "fields, infinite inventory items, completed research")] = False,
    visibility: Visibility = "player",
    ids: Annotated[list[str] | None, Field(description="Only the main records that have one of these "
                                                       "values as an id (fields id or *_id, e.g. a MISSION "
                                                       "id) or template name (*_t), or that have a "
                                                       "sub-record with it as a template name (e.g. "
                                                       "M_CHOSEN chosen_t under a MISSION; sub-record id "
                                                       "fields do not count), each with all its "
                                                       "sub-records, shown whole. Plain ids apply to "
                                                       "every section asked for; 'SECTION:ID' (e.g. "
                                                       "'build_items:SniperRifle_MG_Schematic') only to "
                                                       "that section. A section no id applies to is "
                                                       "returned whole")] = None,
) -> str:
    """Sections of the latest export. Each record is followed by its sub-records; a soldier's
    abilities are merged into one S_ABILS line. The last lines say what was omitted and which
    fields the game UI does not show."""
    return _run(xq.get_text, sections=sections, full=full, full_hint="full=true", visibility=visibility,
                ids=ids)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def soldier(
    who: Annotated[str, Field(description="Soldier id, name or nickname (or part of one; close spellings "
                                          "are tried last), or 'squad' for every soldier "
                                          "with in_squad=1")],
    visibility: Visibility = "player",
) -> str:
    """One soldier (or the squad) with stats, abilities, equipment, traits and bonds together. The
    first lines say how the name was matched; when several soldiers match, only a list of them is
    returned, to ask again by id."""
    return _run(xq.soldier_text, who=who, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def roster(
    top: Annotated[int, Field(description="How many soldiers, in roster order, are the main force "
                                          "(ROSTER_MAIN); the rest are ROSTER_REST", ge=0)] = 20,
    visibility: Annotated[Literal["player", "all"],
                          Field(description="player (default): only what the player can know. all: "
                                            "also spoilers, named in the last lines")] = "player",
) -> str:
    """The soldiers in the barracks, one line each, by rank (highest first), then id. The first
    `top` get the fields for planning the main force (status and recovery days, will, combat
    intelligence, AP, chips, primary weapon and its upgrade slots, armor, bond); the rest only
    rank, class, combat intelligence, will and status. Facts only. explain ROSTER_MAIN for the
    fields."""
    return _run(xq.roster_text, top=top, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def briefing(
    top: Annotated[int, Field(description="How many soldiers, in roster order, are the main force (the "
                                          "same rule as roster); used for the open chip slots", ge=0)] = 20,
    visibility: Annotated[Literal["player", "all"],
                          Field(description="player (default): computed only from what the player can "
                                            "know. all: also from spoilers; such lines carry spoiler=1")] = "player",
) -> str:
    """Strategic briefing of the latest export in one call: resources, a timeline sorted by hours,
    idle research / proving ground / covert slot / engineers / staff slots, every mission, covert
    actions, contacts and the cheapest contact path to each locked doom source, the Avatar Project,
    the Chosen (knowledge level and the month-end +4), dark events, buyable schematics and the gear
    soldiers carry, GTS, soldiers who cannot deploy, promotions, bonds, psi lab, idle weapon upgrades
    and chips. Facts and values computed by the game's rules (est=1); no advice or priorities.
    B_MISSING lines name what the export lacks. Records are B_*; explain B_DOOM_SRC etc."""
    return _run(xq.briefing_text, top=top, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def explain(
    names: Annotated[list[str], Field(description="Record types (SOLDIER), fields (M_ENEMIES.cached_fl, "
                                                  "or a bare field name), or section headings of the "
                                                  "format documentation")],
) -> str:
    """What the format documentation (FORMAT.md) says about records, fields or sections: a record's
    table row, the sentences that name a field, or a whole section, plus pointers to sections."""
    return _run(xq.explain_text, names=names)


if __name__ == "__main__":
    mcp.run()
