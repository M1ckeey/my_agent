import json
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from unittest.mock import patch
from agent.telemetry import capture_calls, record_call
from agent.llm import Message, call_llm
from agent.graph import ResearchGraph
from agent.research_state import ResearchState

class RuntimeLogTests(unittest.TestCase):
    def test_child_logging_and_scope_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'log.jsonl'
            with capture_calls(path, 'task-one'):
                with ThreadPoolExecutor(1) as pool:
                    pool.submit(copy_context().run, record_call, model='fake', status='success').result()
            record_call(model='outside')
            entries=[json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]
            self.assertEqual(len(entries),1)
            self.assertEqual(entries[0]['thread_id'],'task-one')

    def test_unknown_usage_is_null(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'log.jsonl'
            with capture_calls(path, 't'), patch('agent.llm._call_once', return_value=Message('ok',None)):
                call_llm(None, 'fake', [], [])
            self.assertIsNone(json.loads(path.read_text())['total_tokens'])

    def test_critic_records_effective_route_and_budget(self):
        graph=ResearchGraph(critic=lambda s: ('revise', []),verbose=False)
        state=ResearchState(topic='test')
        result=graph._critic(state)
        self.assertEqual(result['reflection_log'][0]['route'],'stop')
        self.assertTrue(result['reflection_log'][0]['critic_invoked'])
        state=ResearchState(topic='test',max_depth=0)
        event=graph._critic(state)['reflection_log'][0]
        self.assertFalse(event['critic_invoked'])
        self.assertTrue(event['budget_exhausted'])
