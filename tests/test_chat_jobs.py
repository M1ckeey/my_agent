import os
import time
import unittest
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

import web_app
from agent.langgraph.lg_states import ResearchState


class BackgroundTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(web_app.app,headers={"X-Workspace":"research"})
        self.url="/api/chat/jobs/"+str(uuid4())+"?generation="+self.client.get("/api/info").json()["instance"]
        self.payload={"question":"offline test","skill":"deep-research"}

    def result(self):
        for _ in range(200):
            data=self.client.get(self.url).json()
            if data.get("state")!="running":
                return data
            time.sleep(.01)
        self.fail("job timeout")

    @patch.dict(os.environ,LLM_API_KEY="dummy")
    @patch("web_app.research_tasks.run_workspace")
    def test_resume(self,run):
        release=Event()
        def worker(*args,**kwargs):
            release.wait(3)
            return ResearchState(topic="test",report="done")
        run.side_effect=worker
        try:
            self.assertEqual(self.client.put(self.url,json=self.payload).status_code,202)
            self.assertEqual(self.client.put(self.url,json=self.payload).json()["state"],"running")
            self.assertEqual(TestClient(web_app.app).get(self.url).json()["state"],"running")
        finally:
            release.set()
        self.assertEqual(self.result()["result"]["answer"],"done")
        self.assertEqual(self.client.put(self.url,json=self.payload).json()["state"],"done")
        self.assertEqual(run.call_count,1)

    def test_interruption(self):
        self.assertEqual(self.client.get(self.url).status_code,404)
        self.assertEqual(self.client.put(self.url+"old",json=self.payload).status_code,410)
        self.assertEqual(TestClient(web_app.app).put(self.url,json=self.payload).status_code,403)

    def test_failure(self):
        with patch.dict(os.environ,LLM_API_KEY=""):
            self.client.put(self.url,json=self.payload)
            self.assertIn("LLM_API_KEY",self.result()["detail"])
