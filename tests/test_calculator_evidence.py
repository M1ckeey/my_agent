import json
import unittest
from unittest.mock import patch
from agent.context import ContextManager
from agent.state import ResearchFinding
from agent.langgraph.lg_states import ResearchState, ResearchSubQuestion
from agent.langgraph.lg_nodes import _default_write, _default_validate

class CalculatorEvidenceTests(unittest.TestCase):
    def calc(self, result='307200000', expression='100000 * 768 * 4'):
        return ResearchFinding(content=result,source='calculator',source_type='calculator',query=json.dumps({'expression':expression}),subquestion_id='q1')
    def test_writer_preserves_calculation_and_validator_separates_it(self):
        state=ResearchState(topic='vector bytes',subquestions=[ResearchSubQuestion(id='q1',question='bytes?')],findings=[self.calc(),self.calc('292.96875','307200000 / 1048576')])
        with patch('agent.langgraph.lg_nodes._synthesize_answers',return_value={}):
            state.report=_default_write(state)
        self.assertIn('100000 * 768 * 4 = 307200000',state.report)
        self.assertIn('307200000 / 1048576 = 292.96875',state.report)
        self.assertNotIn('信息不足：',state.report)
        records=[r for r in _default_validate(state) if r['type']=='calculation']
        self.assertEqual(len(records),2)
        self.assertTrue(all(r['exists'] and r['supported'] for r in records))
        self.assertNotEqual(records[0]['source'],records[1]['source'])
    def test_calculation_survives_compaction_and_is_not_summarized(self):
        findings=[ResearchFinding(content='web',source='https://x/'+str(i),source_type='web_search') for i in range(32)]+[self.calc(),self.calc('2','1+1')]
        result=ContextManager().compress(findings,summarizer=lambda *a: self.fail('calculations must not be summarized together'))
        self.assertEqual(sum(f.source_type=='calculator' for f in result),2)
    def test_malformed_calculation_not_accepted(self):
        state=ResearchState(topic='t',subquestions=[ResearchSubQuestion(id='q1',question='q')],findings=[self.calc('error')])
        with patch('agent.langgraph.lg_nodes._synthesize_answers',return_value={}):
            self.assertIn('信息不足：',_default_write(state))
