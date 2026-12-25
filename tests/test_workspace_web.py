import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from agent.state import AgentState
from web_app import app


class WebTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, headers={"X-Workspace": "research"})

    def test_home(self):
        home = self.client.get("/").text
        self.assertIn("科研工作台", home)
        for path in ("/","/tasks","/papers","/projects"):
            html = self.client.get(path).text
            self.assertIn('href="/#chat">对话</a>', html)
            self.assertIn('>运行</a>', html)
        self.assertIn("Loomind — Weaving Knowledge into Discovery.", home)
        self.assertIn("编织知识，探索未知。", home)
        self.assertIn("Loomind", self.client.get("/papers").text)
        self.assertEqual(self.client.get("/static/mark.svg").status_code, 200)
        self.assertIn("paper-reading", self.client.get("/api/info").json()["skills"])

    def test_foreign_origin(self):
        response = self.client.post("/api/chat", json={"question": "hi"},
                                    headers={"Origin": "https://example.org"})
        self.assertEqual(response.status_code, 403)

    @patch.dict(os.environ, LLM_API_KEY="dummy")
    @patch("web_app.research_tasks.run_workspace")
    @patch("web_app.run_agent")
    def test_chat(self, run, graph):
        run.return_value = AgentState(task="test", final_answer="**OK** <script>x</script>")
        response = self.client.post("/api/chat", json={
            "question": "分析", "skill": "paper-reading",
            "history": [{"question": "a", "answer": "earlier answer"}]})
        self.assertEqual(response.status_code, 200)
        graph.assert_not_called()
        self.assertIn("分析", run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs["max_steps"], 8)
        self.assertIn("earlier answer", run.call_args.args[0])
        self.assertIn("复现", run.call_args.args[0])
        self.assertEqual(response.json()["engine"], "react")
        self.client.post("/api/chat", json={"question":"请深入研究"})
        run.assert_called_with("请深入研究", verbose=False, max_steps=8)
        graph.assert_not_called()
        self.assertIn("<strong>OK</strong>", response.json()["rendered"])
        self.assertNotIn("<script>", response.json()["rendered"])

    @patch.dict(os.environ, LLM_API_KEY="dummy", SUBAGENT_MAX_TASKS="2")
    @patch("web_app.research_tasks.run_workspace")
    def test_react_delegates_without_graph(self, graph):
        from agent.llm import FunctionCall, Message, ToolCall
        call = ToolCall("dispatch", FunctionCall("delegate", '{"tasks":["one","two"]}'))
        with patch("agent.loop.call_llm", side_effect=[
            Message("", [call]), Message("summary", None)
        ]) as main, patch("agent.subagent.call_llm", return_value=Message("result", None)) as child:
            response = self.client.post("/api/chat", json={"question":"compare"})
        self.assertEqual(response.json()["tools"], ["delegate"])
        self.assertEqual(child.call_count, 2)
        self.assertIn("delegate", [t["function"]["name"] for t in main.call_args_list[0].args[3]])
        for request in child.call_args_list:
            self.assertNotIn("delegate", [t["function"]["name"] for t in request.args[3]])
        graph.assert_not_called()

    @patch.dict(os.environ, LLM_API_KEY="dummy")
    @patch("web_app.research_tasks.run_workspace")
    @patch("web_app.run_agent")
    def test_skill_metadata_routes_same_name(self, react, graph):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from agent.langgraph.lg_states import ResearchState
        from tools import to_openai_tools
        react.return_value = AgentState(task="q", final_answer="ok")
        graph.return_value = ResearchState(topic="q", report="ok")
        with TemporaryDirectory() as root, patch("tools.research.SKILLS", Path(root)):
            path = Path(root) / "custom" / "SKILL.md"
            path.parent.mkdir()
            for declaration, expected in [("", "react"), ("executor: langgraph\n", "langgraph"),
                                          ("executor: unknown\n", None)]:
                path.write_text("---\nname: custom\ndescription: test\n"+declaration+"---\nGuidance", encoding="utf8")
                self.assertEqual(self.client.get("/api/info").json()["executors"].get("custom"), expected)
                spec, = to_openai_tools(only=["load_skill"])
                self.assertEqual("custom" in spec["function"]["description"], expected == "react")
                response = self.client.post("/api/chat", json={"question":"q","skill":"custom"})
                if expected:
                    self.assertEqual(response.json()["engine"], expected)
                else:
                    self.assertEqual(response.status_code, 422)
        react.assert_called_once()
        graph.assert_called_once()
