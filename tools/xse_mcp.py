# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2,<3"]
# ///
"""Local stdio MCP server for WOTCStrategyExport.

Exposes the status, get, soldier, roster, briefing, and explain commands from xse_query.py.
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
        "Read XCOM 2: War of the Chosen strategy-layer state from the latest WOTCStrategyExport "
        "export in Launch.log. "
        "Call status first to check how old the export is. "
        "If the export uses a different format version than these tools read, the tool returns an "
        "error explaining what to do. "
        "Every result starts with the export it came from, including seq, date, and screen. "
        "Output lines use RECORD|field=value|... format. "
        "Call explain with a record or field name, such as M_ENEMIES, M_ENEMIES.cached_fl, or "
        "in_squad, to read the matching part of the format documentation. "
        "Call briefing to gather the facts for most strategic questions in one call; its header "
        "also shows how old the export is. "
        "Call roster to list soldiers one line each."
    ),
)


Visibility = Annotated[
    Literal["player", "all", "spoiler"],
    Field(description="Controls spoiler visibility. "
                      "player (default): only what the player can know in the game. "
                      "all: include spoilers, listed in the last lines. "
                      "spoiler: only spoilers, plus the id fields that place them. "
                      "Ask for spoilers only when the player wants them."),
]


def _run(fn, **kwargs) -> str:
    try:
        return fn(**kwargs)
    except xq.XseError as e:
        return f"# error: {e}"


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def status() -> str:
    """Return metadata for the latest export and whether it may be out of date.

    Shows seq, load, date, screen, trigger, and campaign, plus when the export was written in real
    time. Also reports whether it came from an earlier game process, and the last SKIP or PHASE
    line logged after it.
    """
    return _run(xq.status_text)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def get(
    sections: Annotated[list[str], Field(description=f"Section names, or 'all'. Sections: {SECTIONS}")],
    full: Annotated[bool, Field(description="Include fields and records omitted by default: summary, "
                                            "desc, infinite inventory items, and completed research.")] = False,
    visibility: Visibility = "player",
    ids: Annotated[list[str] | None, Field(description="Return only matching main records with all of their "
                                                       "sub-records, shown whole. A main record matches on an "
                                                       "id field (id or *_id, such as a MISSION id) or a "
                                                       "template name (*_t). A group also matches when a "
                                                       "sub-record has the value as a template name, such as "
                                                       "M_CHOSEN chosen_t under a MISSION; sub-record id "
                                                       "fields do not count. Plain ids apply to every "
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
                                          "soldier with in_squad=1.")],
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
                                            "all: include spoilers, listed in the last lines.")] = "player",
) -> str:
    """Return barracks soldiers, one line each, sorted by rank (highest first), then id.

    - The first `top` soldiers get main-force planning fields: status and recovery days, will,
      combat intelligence, AP, chips, primary weapon and its upgrade slots, armor, and bond.
    - The rest get only rank, class, combat intelligence, will, and status.

    Facts only. Call explain with ROSTER_MAIN for the field definitions.
    """
    return _run(xq.roster_text, top=top, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def briefing(
    top: Annotated[int, Field(description="Number of soldiers in roster order treated as the main "
                                          "force, using the same rule as roster. Used for open chip "
                                          "slots.", ge=0)] = 20,
    visibility: Annotated[Literal["player", "all"],
                          Field(description="player (default): computed only from what the player can "
                                            "know. all: also use spoilers; lines using them carry "
                                            "spoiler=1.")] = "player",
) -> str:
    """Return a strategic briefing of the latest export in one call.

    Covers:
    - resources and a timeline sorted by hours;
    - idle research, proving ground, covert slot, engineers, and staff slots;
    - every mission, covert actions, contacts, and the cheapest contact path to each locked doom source;
    - the Avatar Project, the Chosen (knowledge level and month-end +4), and dark events;
    - buyable schematics, the gear soldiers carry, and GTS;
    - soldiers who cannot deploy, promotions, bonds, psi lab, and idle weapon upgrades and chips.

    Reports only facts and values computed by game rules (est=1), with no advice or priorities.
    B_MISSING lines name what the export lacks.
    Records start with B_*; call explain with names such as B_DOOM_SRC for details.
    """
    return _run(xq.briefing_text, top=top, visibility=visibility)


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def explain(
    names: Annotated[list[str], Field(description="Record types such as SOLDIER, fields such as "
                                                  "M_ENEMIES.cached_fl or a bare field name, or "
                                                  "section headings from the format documentation.")],
) -> str:
    """Return what the format documentation (FORMAT.md) says about the given records, fields, or sections.

    Returns a record's table row, the sentences that name a field, or a whole section, plus
    pointers to sections.
    """
    return _run(xq.explain_text, names=names)


if __name__ == "__main__":
    mcp.run()
