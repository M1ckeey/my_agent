import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from tools.mcp_local import feishu_mcp as fs
from web_app import app


class DocsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = patch("experiments.DB", Path(tmp.name)/"test.db")
        db.start()
        self.addCleanup(db.stop)
        self.client = TestClient(app, headers={"X-Workspace":"research"})
        self.url = "/api/experiments"
        self.body = dict(title="基线", project="Test", day="2026-01-01", status="进行中",
                         document="## 日志\n- 完成\n<script>x</script>")
        self.assertEqual(self.client.post(self.url, json=self.body).status_code, 201)

    def test_preview(self):
        html = self.client.post(self.url+"/preview",json=self.body).json()["html"]
        self.assertIn("<h2>",html)
        self.assertNotIn("<script>",html)
        self.assertEqual(self.client.get(self.url).json()[0]["document"],self.body["document"])

    @patch.dict("os.environ",FEISHU_FOLDER_TOKEN="folder")
    @patch("tools.mcp_local.feishu_mcp.auth",return_value="dummy")
    @patch("tools.mcp_local.feishu_mcp.request")
    def test_publish(self,request,auth):
        request.side_effect = [{"data":{"document":{"document_id":"Test1"}}},
                               ValueError("busy"), {}, {}, {"data":{"content":"ok"}}]
        with self.assertRaises(ValueError):
            fs.publish(1,1)
        self.assertEqual(fs.publish(1,1),"Test1")
        self.assertEqual(request.call_args_list[1].args[3],request.call_args_list[2].args[3])
        self.assertEqual(fs.publish(1,1),"Test1")
        self.assertEqual(request.call_count,3)
        self.client.put(self.url+"/1?version=1",json=self.body)
        self.assertEqual(fs.publish(1,2),"Test1")
        self.assertEqual(fs.read_experiment(1),"ok")
        self.assertEqual(self.client.get(self.url+"/1/feishu").json()["published"],2)
        self.client.delete(self.url+"/1?version=2")
        with self.assertRaises(ValueError):
            fs.read_experiment(1)
