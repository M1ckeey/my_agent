from tests.pg_fixture import isolate
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import experiments
import projects
from web_app import app


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        isolate(self)
        self.path = Path(tmp.name)/"experiments.sqlite3"
        self.client = TestClient(app, headers={"X-Workspace":"research"})
        self.item = dict(title="A",project="VLN",day="2026-12-01",status="已完成",document="记录")

    def test_old_db(self):
        db = sqlite3.connect(self.path)
        db.executescript("""CREATE TABLE experiments(id INTEGER PRIMARY KEY AUTOINCREMENT,
            version INTEGER NOT NULL DEFAULT 1,body TEXT NOT NULL);
            CREATE TABLE feishu_links(experiment INTEGER PRIMARY KEY,document TEXT,published INTEGER);
            INSERT INTO feishu_links VALUES(9,'doc',3);""")
        for i in [5,9]:
            db.execute("INSERT INTO experiments VALUES(?,3,?)",(i,json.dumps(self.item)))
        db.commit()
        db.close()
        for _ in range(2):
            from migrate_postgres import migrate
            migrate(self.path.parent)
            records=self.client.get("/api/projects").json()
            self.assertEqual(len(records),1)
            self.assertEqual(records[0]["experiments"],2)
        self.assertEqual(experiments.status(9)["published"],3)
        self.assertEqual(experiments.experiments()[0]["version"],3)
        self.assertEqual(self.client.put("/api/projects/1",json={"name":"VLN-CE","version":1}).status_code,200)
        r=experiments.experiments()[0]
        self.assertEqual((r["project_id"],r["project"],r["version"],r["document"]),(1,"VLN-CE",4,"记录"))
        self.assertEqual(self.client.put("/api/experiments/9?version=3",json=self.item).status_code,409)
        self.assertEqual(len(projects.projects()),1)

    def test_relations(self):
        c=self.client
        c.post("/api/projects",json={"name":"VLN"})
        self.assertEqual(c.post("/api/projects",json={"name":" VLN "}).status_code,409)
        self.assertEqual(c.post("/api/experiments",json=self.item).json()["project_id"],1)
        other=c.post("/api/projects",json={"name":"AI"}).json()["id"]
        c.post("/api/projects/1/entries",json=dict(kind="hypotheses",content="check"))
        url="/api/projects/1/hypotheses/1/experiments/1"
        self.assertEqual(c.post(url.replace("projects/1",f"projects/{other}")).status_code,409)
        self.assertEqual(c.post(url).status_code,200)
        self.assertEqual(c.put("/api/experiments/1?version=1",json=dict(self.item,project="AI")).status_code,409)
        c.delete("/api/experiments/1?version=1")
        self.assertFalse(projects.overview(1)["links"])
        paper=dict(paper="2612.12345",version=1,title="test",abstract="hello")
        with patch("paper_digest.report",return_value={"papers":[paper]}):
            for _ in range(2):
                self.assertEqual(c.post("/api/projects/1/papers/1/0").status_code,200)
        note=dict(kind="notes",content="idea",paper_id=1)
        self.assertEqual(c.post(f"/api/projects/{other}/entries",json=note).status_code,409)
        self.assertEqual(c.post("/api/projects/1/entries",json=note).status_code,200)
        projects.add_paper(other,paper)
        self.assertEqual(len(projects.overview(1)["papers"]),1)
        self.assertEqual(projects.overview(other)["papers"][0]["id"],1)

    def test_archives(self):
        self.client.post("/api/projects",json={"name":"VLN"})
        run=SimpleNamespace(run_id="r",thread_id="t",topic="study",status="done",report="answer",
                            findings=[SimpleNamespace(content="proof",source="url",source_type="web")])
        for _ in range(2):
            projects.archive_run(1,run)
            self.client.post("/api/projects/1/conversations",json={"turns":[dict(question="q",answer="a")]})
        item=projects.overview(1)
        self.assertEqual(len(item["conversations"]),1)
        self.assertEqual(len(item["runs"][0]["findings"]),1)
        self.assertEqual(item["runs"][0]["content"],"answer")
