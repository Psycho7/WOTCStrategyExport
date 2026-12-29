"""Smoke test for tools/xse_mcp.py through the MCP SDK's in-memory client.

Skipped when the mcp package is not installed. To run it:
    uv run --with "mcp>=2,<3" python -m unittest discover -s tools/tests -p "test_*.py"
"""
import asyncio
import importlib.util
import os
import sys
import unittest
from unittest import mock

from test_xse_query import V, TempLogs, body, export  # also puts tools/ on sys.path

HAVE_MCP = sys.version_info >= (3, 11) and importlib.util.find_spec("mcp") is not None


@unittest.skipUnless(HAVE_MCP, "mcp package not installed")
class McpTest(TempLogs):
    def setUp(self):
        super().setUp()
        self.launch(*export(9))
        self.enterContext(mock.patch.dict(os.environ, XSE_LOG_DIR=str(self.dir)))

    def call(self, calls):
        from mcp import Client
        import xse_mcp

        async def run():
            async with Client(xse_mcp.mcp, raise_exceptions=True) as c:
                tools = {t.name: t for t in (await c.list_tools()).tools}
                results = [await c.call_tool(name, args) for name, args in calls]
                return tools, results
        return asyncio.run(run())

    def test_tools(self):
        tools, (status, get, missing, soldier, one, explain) = self.call([
            ("status", {}),
            ("get", {"sections": ["research"]}),
            ("get", {"sections": ["research"], "full": True}),
            ("soldier", {"who": "squad"}),
            ("get", {"sections": ["all"], "ids": ["2"]}),
            ("explain", {"names": ["M_ENEMIES.cached_fl"]}),
        ])
        self.assertEqual(sorted(tools), ["briefing", "changes", "covert", "explain", "get", "guerrilla", "planning", "roster",
                                        "soldier", "sortie", "status", "timeline"])
        self.assertTrue(all(t.annotations.read_only_hint for t in tools.values()))
        for r in (status, get, missing, soldier, one, explain):
            self.assertFalse(r.is_error)
            self.assertIsNone(r.structured_content)
        self.assertIn(f"export: v={V} seq=9", status.content[0].text)
        self.assertIn("# omitted: summary×1, R_DONE×1 (full=true to include)", get.content[0].text)
        self.assertIn("R_DONE|tech=D|tech_t=D1", missing.content[0].text)
        self.assertIn("S_ABILS|id=1|", soldier.content[0].text)
        self.assertEqual([l.split("|", 1)[0] for l in body(one.content[0].text)],
                         ["SECTION", "SOLDIER", "S_ITEM", "S_BOND"])
        self.assertIn("# picked by id: 1 of the 2 records in this section", one.content[0].text)
        self.assertIn("M_ENEMIES: cached_fl（", explain.content[0].text)
        for name in ("get", "soldier"):
            self.assertIn("visibility", tools[name].input_schema["properties"])

    def test_briefing(self):
        _, (player, full) = self.call([("briefing", {"top": 1}),
                                       ("briefing", {"visibility": "all"})])
        self.assertFalse(player.is_error)
        self.assertIn("top=1 visibility=player", player.content[0].text)
        self.assertIn("B_RES|supplies=100|intel=5", player.content[0].text)
        self.assertIn("top=20 visibility=all", full.content[0].text)

    def test_error_is_text(self):
        (self.dir / "Launch.log").write_bytes(b"no exports\r\n")
        _, (r,) = self.call([("status", {})])
        self.assertTrue(r.content[0].text.startswith("# error: No complete XSE export found"))


if __name__ == "__main__":
    unittest.main()
