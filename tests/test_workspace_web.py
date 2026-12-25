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
        self.assertIn("科研工作台", self.client.get("/").text)
        self.assertIn("paper-reading", self.client.get("/api/info").json()["skills"])

    def test_foreign_origin(self):
        response = self.client.post("/api/chat", json={"question": "hi"},
                                    headers={"Origin": "https://example.org"})
        self.assertEqual(response.status_code, 403)

    @patch.dict(os.environ, LLM_API_KEY="dummy")
    @patch("web_app.run_agent")
    def test_chat(self, run):
        run.return_value = AgentState(task="test", final_answer="**OK** <script>x</script>")
        response = self.client.post("/api/chat", json={
            "question": "分析", "skill": "paper-reading",
            "history": [{"question": "a", "answer": "earlier answer"}]})
        self.assertEqual(response.status_code, 200)
        self.assertIn("earlier answer", run.call_args.args[0])
        self.assertIn("复现", run.call_args.args[0])
        self.assertIn("<strong>OK</strong>", response.json()["rendered"])
        self.assertNotIn("<script>", response.json()["rendered"])
