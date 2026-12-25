import json
import tempfile
import unittest
from pathlib import Path
from eval.cost import calculate, summarize

class CostTests(unittest.TestCase):
    def setUp(self):
        self.rates={'currency':'TEST','as_of':'2026-12-09','source':'synthetic test rates','models':{'fake':{'input_per_million':2,'output_per_million':8,'cached_input_per_million':1}}}
        self.event={'model':'fake','status':'success','input_tokens':1000000,'output_tokens':100000,'cached_input_tokens':400000}
    def test_cache_not_double_counted(self):
        self.assertAlmostEqual(calculate([self.event],self.rates)['amount'],2.4)
    def test_partial_does_not_claim_total(self):
        value=calculate([self.event,{'status':'failed'}],self.rates)
        self.assertIsNone(value['amount'])
        self.assertEqual(value['known_amount'],2.4)
    def test_cache_unknown_not_zero(self):
        self.event.pop('cached_input_tokens')
        self.assertEqual(calculate([self.event],self.rates)['status'],'unavailable')
    def test_snapshot_and_all_attempts(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'logs').mkdir()
            rates=root/'rates.json'; rates.write_text(json.dumps(self.rates))
            for name in ('q001_first','q001_retry'):
                (root/'logs'/f'{name}.jsonl').write_text(json.dumps(self.event)+'\n')
            result=summarize(root,rates)
            self.assertEqual(result['per_question']['q001']['amount'],4.8)
            self.rates['models']['fake']['input_per_million']=99
            rates.write_text(json.dumps(self.rates))
            with self.assertRaises(ValueError): summarize(root,rates)
