"""Budget gates must work identically without a live provider."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from eval import budget100 as b
from eval.budget100_score import verify


class BudgetTest(unittest.TestCase):
    def call(self, prior, cost):
        state = dict(id="test",usage=list(prior),passed=False)
        token = b.runner.ACTIVE.set(state)
        def fake(client,model,messages,tools):
            state["usage"].append(cost)
            return SimpleNamespace(content="answer",tool_calls=[])
        try:
            with patch.object(b,"original_call",side_effect=fake) as call:
                result = b.budget_call(None,None,[],["calculator"])
            return state,call,result
        finally:
            b.runner.ACTIVE.reset(token)

    def test_force_final(self):
        state,call,result = self.call([[4800,300,5100]],[5200,500,5700])
        self.assertEqual(call.call_args.args[3],[])
        self.assertEqual(result.content,"answer")
        self.assertEqual(state["budget_log"],[[10900,True]])

    def test_boundary(self):
        for extra in (0,1):
            state,_,result = self.call([[4500,200,4700],[5000,300,5300]],[5200,800+extra,6000+extra])
            self.assertEqual(result.content,"" if extra else "answer")
            state["budget_log"][:0] = [[16000,False],[11300,False]]
            verify(state)
            if extra:
                state["passed"] = True
                with self.assertRaises(ValueError):
                    verify(state)

    def test_exhausted(self):
        state,call,result = self.call([[5000,1000,6000],[5200,300,5500]],None)
        call.assert_not_called()
        self.assertEqual(state["stop"],"insufficient")
        self.assertFalse(result.content)
