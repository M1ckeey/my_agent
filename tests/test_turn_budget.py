import unittest
from unittest.mock import patch
from types import SimpleNamespace
from agent.llm import Message
from agent.loop import run_agent
from web_app import app
from fastapi.testclient import TestClient


def tool():
    return Message(content=None, tool_calls=[SimpleNamespace(id="a",function=SimpleNamespace(
        name="calculator",arguments='{"expression":"2+2"}'))],total_tokens=3)


@patch("agent.loop.get_client",return_value=None)
class TurnBudgetTests(unittest.TestCase):
    def test_final_turn(self,_):
        with patch("agent.loop.call_llm",side_effect=[tool(),Message("答案是 4",[],total_tokens=5)]) as model:
            state=run_agent("2+2",max_steps=2,verbose=False)
        self.assertEqual(state.final_answer,"答案是 4")
        self.assertEqual(state.token_used,8)
        self.assertEqual(model.call_count,2)
        self.assertEqual(model.call_args.args[3],[])
        self.assertEqual(model.call_args.args[2][-2]["role"],"tool")

    def test_fallback(self,_):
        for last in (tool(),RuntimeError("offline"),Message("",[])):
            with patch("agent.loop.call_llm",side_effect=[tool(),last]):
                state=run_agent("2+2",max_steps=2,verbose=False)
            self.assertIn("4",state.final_answer)
            self.assertEqual([s.action for s in state.steps],["calculator","finish"])

    def test_early_finish(self,_):
        with patch("agent.loop.call_llm",return_value=Message("ok",[])) as model:
            self.assertEqual(run_agent("hello",verbose=False).final_answer,"ok")
            model.assert_called_once()

    def test_api_limit(self,_):
        client=TestClient(app,headers={"X-Workspace":"research"})
        self.assertEqual(client.post("/api/chat",json={"question":"test","max_steps":25}).status_code,422)
