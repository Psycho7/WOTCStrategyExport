"""Smoke test for tools/xse_mcp.py through the MCP SDK's in-memory client.

Skipped when the mcp package is not installed. To run it:
    uv run --python 3.12 --with "mcp>=2,<3" python -m unittest discover -s tools/tests -p "test_*.py"
"""
import asyncio
import importlib.util
import os
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

HAVE_MCP = sys.version_info >= (3, 11) and importlib.util.find_spec("mcp") is not None


@unittest.skipUnless(HAVE_MCP, "mcp package not installed")
class McpTest(unittest.TestCase):
    def setUp(self):
        from test_xse_query import export, log_text
        import tempfile, shutil
        self.dir = Path(tempfile.mkdtemp(prefix="xse_mcp_test_"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        (self.dir / "Launch.log").write_bytes(log_text(*export(9)).encode("utf-8"))
        old = os.environ.get("XSE_LOG_DIR")
        os.environ["XSE_LOG_DIR"] = str(self.dir)
        self.addCleanup(lambda: os.environ.pop("XSE_LOG_DIR") if old is None
                        else os.environ.__setitem__("XSE_LOG_DIR", old))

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
        tools, (status, get, missing, soldier) = self.call([
            ("status", {}),
            ("get", {"sections": ["research"]}),
            ("get", {"sections": ["research"], "full": True}),
            ("soldier", {"who": "squad"}),
        ])
        self.assertEqual(sorted(tools), ["get", "soldier", "status"])
        self.assertTrue(all(t.annotations.read_only_hint for t in tools.values()))
        for r in (status, get, missing, soldier):
            self.assertFalse(r.is_error)
            self.assertIsNone(r.structured_content)
        self.assertIn("export: v=7 seq=9", status.content[0].text)
        self.assertIn("# omitted: summary×1, R_DONE×1 (full=true to include)", get.content[0].text)
        self.assertIn("R_DONE|tech=D|tech_t=D1", missing.content[0].text)
        self.assertIn("S_ABILS|id=1|", soldier.content[0].text)
        self.assertIn("visibility", tools["get"].input_schema["properties"])
        self.assertIn("visibility", tools["soldier"].input_schema["properties"])

    def test_error_is_text(self):
        (self.dir / "Launch.log").write_bytes(b"no exports\r\n")
        _, (r,) = self.call([("status", {})])
        self.assertTrue(r.content[0].text.startswith("# error: No complete XSE export found"))


if __name__ == "__main__":
    unittest.main()
