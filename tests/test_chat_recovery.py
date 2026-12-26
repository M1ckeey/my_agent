import os
import time
import unittest
from threading import Event
from uuid import UUID, uuid4
from unittest.mock import patch
import psycopg
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient

from agent.llm import Message, FunctionCall, ToolCall
import chat_store
from web_app import app


def calls(*names):
    return Message("", [ToolCall(str(i),FunctionCall(n,"{}")) for i,n in enumerate(names)],total_tokens=9)


@unittest.skipUnless(os.getenv("TEST_POSTGRES_URL"), "requires a test PostgreSQL connection")
class Recovery(unittest.TestCase):
    def setUp(self):
        # Isolate even DDL from the real chat and graph tables.
        base = os.environ["TEST_POSTGRES_URL"]
        schema = "test_chat_"+uuid4().hex
        with psycopg.connect(base) as db:
            db.execute("CREATE SCHEMA "+schema)
        def cleanup():
            with psycopg.connect(base) as db:
                db.execute("DROP SCHEMA "+schema+" CASCADE")
        self.addCleanup(cleanup)
        self.enterContext(patch.dict(os.environ,LLM_API_KEY="dummy",
            RESEARCH_DATABASE_URL=make_conninfo(base,options="-csearch_path="+schema)))
        self.client=TestClient(app,headers={"X-Workspace":"research"})
        self.key=uuid4()
        self.url="/api/runs/"+str(self.key)
        self.session=uuid4()
        self.enterContext(patch.dict(os.environ,LOOM_REFLECTION="0"))
        self.model=self.enterContext(patch("agent.loop.call_llm"))
        self.tool=self.enterContext(patch("agent.loop.run_tool",return_value="evidence"))

    def start(self):
        r=self.client.put(self.url,params={"session":str(self.session)},json={"question":"test"})
        self.assertEqual(r.status_code,202,r.text)

    def wait(self,expected):
        for _ in range(150):
            data=self.client.get(self.url).json()
            if data["state"]!="running":
                self.assertEqual(data["state"],expected,data)
                return data
            time.sleep(.03)
        self.fail("timeout")

    def resume(self):
        response=self.client.post(self.url+"/resume")
        self.assertEqual(response.status_code,202,response.text)
        self.assertNotEqual(response.json()["id"],str(self.key))
        self.assertEqual(response.json()["recovered_from_run_id"],str(self.key))
        self.key=UUID(response.json()["id"])
        self.url="/api/runs/"+str(self.key)

    def test_model_failure(self):
        self.model.side_effect=[calls("calculator"),RuntimeError(),Message("answer",None,total_tokens=4)]
        self.start()
        self.wait("failed")
        with chat_store.connect() as db:
            phases=[r["phase"] for r in db.execute("SELECT data_json->>'phase' AS phase FROM loom_run_checkpoints")]
        self.assertEqual(phases,["before_model"])
        old=self.url
        events=self.client.get(old+"/events").json()["events"]
        self.assertEqual([e["type"] for e in events],["run_started","before_model","model_tools","tool_call","tool_result","after_tools","before_model","failed"])
        self.resume()
        result=self.wait("done")["result"]
        self.assertEqual(self.client.get(old).json()["state"],"failed")
        self.assertEqual(self.client.post(old+"/resume").status_code,409)
        self.assertEqual(len(self.client.get("/api/runs").json()),2)
        self.assertEqual(len(self.client.get("/api/conversations").json()[0]["turns"]),1)
        self.assertEqual(result["tokens"],13)
        self.assertEqual(self.tool.call_count,1)
        self.assertEqual(self.model.call_args.args[2][-1]["content"],"evidence")
        self.start()
        self.assertEqual(self.model.call_count,3)
        self.assertEqual(self.client.post(self.url+"/resume").status_code,409)
        self.assertEqual(self.client.get("/api/conversations").json()[0]["turns"][0]["result"],result)

    def test_cancel(self):
        started,release=Event(),Event()
        def blocked(*args):
            started.set()
            release.wait(5)
            return "result"
        self.tool.side_effect=blocked
        self.model.side_effect=[calls("one","two"),Message("answer",None)]
        self.start()
        self.assertTrue(started.wait(4))
        self.assertEqual(self.client.post(self.url+"/resume").status_code,409)
        self.assertEqual(self.client.post(self.url+"/cancel").status_code,200)
        release.set()
        self.wait("cancelled")
        self.assertEqual(self.tool.call_count,1)
        self.resume()
        self.wait("done")
        self.assertEqual([c.args[0] for c in self.tool.call_args_list],["one","two"])

    def test_uncertain(self):
        self.tool.side_effect=RuntimeError()
        self.model.side_effect=[calls("write"),Message("answer",None)]
        self.start()
        self.assertEqual(self.wait("failed")["uncertain"],"write")
        with chat_store.connect() as db:
            db.execute("UPDATE loom_chat_runs SET status='running'")
        self.wait("interrupted")
        self.assertEqual(self.client.post(self.url+"/resume").status_code,409)
        response=self.client.post(self.url+"/resume?decision=skip")
        self.assertEqual(response.status_code,202)
        self.url="/api/runs/"+response.json()["id"]
        self.wait("done")
        self.tool.assert_called_once()

    def test_import(self):
        row=dict(id=str(self.key),session_id=str(self.session),question="hi",answer="old",rendered="<script>")
        for _ in range(2):
            self.assertEqual(self.client.post("/api/conversations/import",json=[row]).status_code,200)
        turns=self.client.get("/api/conversations").json()[0]["turns"]
        self.assertEqual(len(turns),1)
        imported=self.client.get("/api/runs").json()[0]
        self.assertEqual(imported["engine"],"legacy")
        self.assertFalse(imported["resumable"])
        self.assertNotIn("rendered",turns[0]["result"])
        self.assertEqual(self.client.delete("/api/conversations").status_code,200)
        self.assertEqual(self.client.get("/api/conversations").json(),[])

    def test_abrupt_exit(self):
        import subprocess
        import sys
        worker = """
import os,sys,time,web_app
from unittest.mock import patch
from fastapi.testclient import TestClient
from agent.llm import Message, FunctionCall, ToolCall
client=TestClient(web_app.app,headers={"X-Workspace":"research"})
def model(*args,**kwargs):
    if args[2][-1]["role"]=="tool":
        os._exit(37)
    return Message("",[ToolCall("id",FunctionCall("calculator","{}"))])
with patch("agent.loop.call_llm",side_effect=model),patch("agent.loop.run_tool",return_value="saved"):
    assert client.put(sys.argv[1],params={"session":sys.argv[2]},json={"question":"test"}).status_code==202
    time.sleep(12)
"""
        proc=subprocess.run([sys.executable,"-B","-c",worker,self.url,str(self.session)],timeout=25)
        self.assertEqual(proc.returncode,37)
        self.wait("interrupted")
        self.model.return_value=Message("resumed",None)
        self.resume()
        self.assertEqual(self.wait("done")["result"]["answer"],"resumed")
        self.tool.assert_not_called()
        self.assertEqual(self.model.call_args.args[2][-1]["content"],"saved")

    def test_chain(self):
        self.model.side_effect=[RuntimeError(), RuntimeError(), Message("final",None)]
        self.start()
        first=self.key
        self.wait("failed")
        self.resume()
        second=self.key
        self.wait("failed")
        self.resume()
        self.wait("done")
        rows=self.client.get("/api/runs").json()
        self.assertEqual([r["recovered_from_run_id"] for r in rows],[str(second),str(first),None])
        self.assertEqual(len(self.client.get("/api/conversations").json()[0]["turns"]),1)
        with chat_store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) n FROM loom_run_checkpoints").fetchone()["n"],3)
            self.assertEqual(db.execute("SELECT status FROM loom_runs WHERE id=%s",(self.key,)).fetchone()["status"],"completed")

    def test_previous_tables(self):
        from psycopg.types.json import Jsonb
        with psycopg.connect(chat_store.url()) as db:
            db.execute(chat_store.DDL.split("ALTER TABLE")[0])
            db.execute("""INSERT INTO loom_chat_runs(id,session_id,question,skill,budget,engine,status)
                       VALUES (%s,%s,'old','','8','react','failed')""",(self.key,self.session))
            for turn in (1,2):
                db.execute("INSERT INTO loom_chat_checkpoints(run_id,payload) VALUES(%s,%s)",
                           (self.key,Jsonb(dict(phase="before_model",turn=turn))))
        with chat_store.connect() as db:
            self.assertEqual(db.execute("SELECT sequence FROM loom_run_checkpoints").fetchall(),[{"sequence":2}])
            self.assertEqual(db.execute("SELECT count(*) n FROM loom_chat_checkpoints").fetchone()["n"],2)

    def test_memory_across_sessions(self):
        self.model.return_value=Message("ok",None)
        def send(question):
            self.key=uuid4()
            self.url="/api/runs/"+str(self.key)
            response=self.client.put(self.url,params={"session":str(uuid4())},json={"question":question})
            self.assertEqual(response.status_code,202,response.text)
            self.wait("done")
            return self.model.call_args.args[2][1]["content"]
        send("请记住，我喜欢先看消融实验")
        url="/api/memory"
        item=self.client.get(url).json()["entries"][0]
        self.assertEqual(item["status"],"pending")
        self.assertEqual(item["source_run_id"],str(self.key))
        self.assertNotIn("消融实验",send("怎么分析这篇文章"))
        rowurl=url+"/"+item["id"]
        item["status"]="active"
        entry=self.client.put(rowurl,json=item).json()["entries"][0]
        self.assertEqual(self.client.put(rowurl,json=item).status_code,409)
        self.assertIn("消融实验",send("怎么分析这篇文章"))
        events=self.client.get(self.url+"/events").json()["events"]
        self.assertTrue(any(e["type"]=="memory_recall" for e in events))
        self.client.put(rowurl,json={**entry,"status":"archived"})
        self.client.post(url,json={"kind":"note","title":"导航指标","summary":"评测约定","content":"VLN 评测参考 SPL"})
        self.assertNotIn("SPL",send("怎么分析这篇文章"))
        self.model.side_effect = [
            Message("",[ToolCall("read1",FunctionCall("memory_read",'{"ids":["M001"]}'))]),
            Message("ok",None)]
        self.assertIn("导航指标",send("VLN 怎么评测"))
        self.assertIn("SPL",self.model.call_args.args[2][-1]["content"])
        self.assertIn("memory_read",[t["function"]["name"] for t in self.model.call_args.args[3]])
        self.assertEqual(self.model.call_count,6)
        self.assertEqual(self.client.post(url,json={"kind":"core","content":"密码 test"}).status_code,422)
        self.assertEqual(self.client.delete(rowurl,params={"version":3}).status_code,200)

    def test_reflection_and_stale_index(self):
        from agent import memory
        self.model.return_value = Message("ok",None)
        self.start()
        self.wait("done")
        reply = Message('[{"title":"环境","summary":"实验机器","content":"使用 V100","evidence":"V100"}]',None)
        with patch("agent.llm.call_llm",return_value=reply):
            memory.reflect(self.key,"实验环境使用 V100","ok")
        item = self.client.get("/api/memory").json()["entries"][0]
        self.assertEqual(item["status"],"pending")
        path = "/api/memory/"+item["id"]
        with chat_store.connect() as db:
            self.assertFalse(memory.prepare(db)[1])
            item = self.client.put(path,json={**item,"status":"active"}).json()["entries"][0]
            prompt,refs,_ = memory.prepare(db)
            self.assertIn("实验机器",prompt)
            self.assertNotIn("V100",prompt)
            self.assertEqual(self.client.put(path,json={**item,"status":"archived"}).status_code,200)
            self.assertNotIn("V100",memory.read(db,refs,'{"ids":["M001"]}',self.key))
