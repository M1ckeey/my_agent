import json
import os
import unittest
from unittest.mock import patch

from tools import run_tool, to_openai_tools
from tools.research import ROOT


class ResearchExtensions(unittest.TestCase):
    def test_skills(self):
        spec, = to_openai_tools(only=["load_skill"])
        for name in ("paper-reading", "literature-review"):
            self.assertIn(name, spec["function"]["description"])
            self.assertIn("1.", run_tool("load_skill", json.dumps({"name": name})))
        self.assertIn("错误", run_tool("load_skill", '{"name":"../.env"}'))

    @patch.dict(os.environ, MY_AGENT_MCP_CONFIG="")
    def test_optional(self):
        self.assertIn("未配置", run_tool("research_mcp", "{}"))

    @patch.dict(os.environ, MY_AGENT_MCP_CONFIG=str(ROOT / "mcp/mcp.example.json"))
    def test_stdio(self):
        def invoke(**kwargs):
            return run_tool("research_mcp", json.dumps(kwargs))
        self.assertEqual(json.loads(invoke()), ["library"])
        self.assertIn("授权", invoke(server="library", tool="delete"))
        tools = json.loads(invoke(server="library"))
        self.assertEqual([t["name"] for t in tools], ["search_papers"])
        result = invoke(server="library", tool="search_papers", arguments={"query": "Transformer"})
        self.assertIn("1706.03762", result)
        self.assertNotIn("1706.03762", invoke(server="library", tool="search_papers",
                                             arguments={"query": "no-such-paper"}))
