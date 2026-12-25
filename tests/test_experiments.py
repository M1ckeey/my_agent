import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from web_app import app


class NotebookTests(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp, patch("experiments.DB", Path(tmp)/"test.db"):
            client = TestClient(app, headers={"X-Workspace": "research"})
            url = "/api/experiments"
            body = dict(title="基线", project="VLN", day="2026-01-01", status="进行中")
            self.assertEqual(client.post(url, json={**body,"title":" "}).status_code, 422)
            self.assertEqual(client.post(url, json=body).status_code, 201)
            path = url + "/1?version=1"
            body.update(metrics="SR=60%")
            self.assertEqual(client.put(path, json=body).status_code, 200)
            self.assertEqual(client.put(path, json=body).status_code, 409)
            self.assertEqual(TestClient(app).get(url).json()[0]["metrics"], "SR=60%")
            self.assertEqual(TestClient(app).delete(url+"/1?version=2").status_code, 403)
            self.assertEqual(client.delete(url+"/1?version=2").status_code, 200)
            self.assertEqual(client.get(url).json(), [])
