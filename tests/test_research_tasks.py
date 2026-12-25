import os
import time
import unittest
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient

import research_tasks as tasks
from agent.langgraph.lg_builder import create_graph
from agent.research_state import ResearchSubQuestion
from agent.state import ResearchFinding
from web_app import app


class ResearchTasksTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, headers={"X-Workspace": "research"})
        self.started, self.release = Event(), Event()
        self.calls = []

        def research(queries):
            self.calls.extend(queries)
            self.started.set()
            self.release.wait(5)
            return [ResearchFinding(content="test", source="test", source_type="test", query=queries[0])]

        def graph(**kwargs):
            return create_graph(**kwargs, planner=lambda topic: [
                ResearchSubQuestion(id="q1", question="one"),
                ResearchSubQuestion(id="q2", question="two")],
                researcher=research, critic=lambda state: "stop",
                writer=lambda state: "test report", validator=lambda state: [])

        self.enterContext(patch.dict(os.environ, RESEARCH_CHECKPOINT_BACKEND="memory", LLM_API_KEY="test"))
        self.enterContext(patch.multiple(tasks, memory=tasks.memory_checkpointer(),
                                         create_graph=graph, active={}, errors={}))
        self.save = self.enterContext(patch.object(tasks, "_save_report"))
        self.addCleanup(self.release.set)

    def wait_for_stop(self):
        for _ in range(200):
            if not tasks.active:
                return
            time.sleep(.02)
        self.fail("worker did not stop")

    def test_workspace_graph(self):
        self.release.set()
        response = self.client.post("/api/chat", json={
            "question": "VLN", "skill": "deep-research", "max_steps": 2,
            "history": [{"question": "prior", "answer": "context"}]})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["answer"], "test report")
        self.assertEqual(result["depth"], 2)
        self.assertEqual(self.calls, ["one", "two"])
        self.save.assert_called_once()
        state = self.save.call_args.args[1]
        self.assertEqual(state.max_depth, 2)
        self.assertIn("评审证据", state.user_instructions)
        self.assertIn("context", state.user_instructions)
        self.assertEqual(state.status, "done")
        task = self.client.get("/api/research").json()["tasks"][0]
        self.assertEqual(task["id"], result["thread_id"])
        self.assertEqual(task["topic"], "VLN")

    def test_pause_resume(self):
        self.assertIn("研究任务中心", self.client.get("/tasks").text)
        url = "/api/research"
        key = self.client.post(url, json={"topic": "test"}).json()["id"]
        self.assertTrue(self.started.wait(5), tasks.errors)
        params = {"key": key}
        self.assertEqual(self.client.post(url+"/resume", params=params).status_code, 409)
        self.assertEqual(self.client.post(url+"/pause", params=params).status_code, 200)
        self.release.set()
        self.wait_for_stop()
        row = self.client.get(url).json()["tasks"][0]
        self.assertEqual((row["done"], row["todo"], row["next"]), (1, 1, ["research"]))
        self.assertEqual(row["topic"], "test")
        self.assertEqual(row["completed"], ["one"])
        self.assertEqual(row["pending"], ["two"])
        self.assertFalse(row["running"])
        self.save.assert_not_called()
        self.assertEqual(self.client.post(url+"/resume", params=params).status_code, 202)
        self.wait_for_stop()
        history = self.client.get(url+"/history", params=params).json()
        self.assertEqual(history["items"][0]["completed"], ["one", "two"])
        self.assertEqual(history["report"], "test report")
        self.assertEqual(history["items"][0]["status"], "done")
        self.assertEqual(self.calls, ["one", "two"])
        self.save.assert_called_once()
        self.assertEqual(self.client.post(url+"/resume", params=params).status_code, 409)

    def test_invalid(self):
        self.assertEqual(self.client.post("/api/research", json={"topic":" "}).status_code, 422)
        self.assertEqual(self.client.get("/api/research/history?key=missing").status_code, 404)
        self.assertEqual(self.client.post("/api/research/pause?key=missing").status_code, 409)
        self.assertEqual(TestClient(app).post("/api/research", json={"topic":"one"}).status_code, 403)
