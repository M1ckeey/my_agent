import json
import tempfile
import unittest
from pathlib import Path
from eval.workflow import compare, render
from eval.score import _seven_for_question

class WorkflowTests(unittest.TestCase):
    def test_comparison_rejects_mismatch_and_missing_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder)/'a', Path(folder)/'b'
            a.mkdir(); b.mkdir()
            value = {'dataset_version':'v1','metric_version':'m1','per_question':[{'id':'q1','status':'done'}], 'seven_metrics':{'coverage':{'status':'pending_review','value':None}}}
            for p in (a,b):
                (p/'summary.json').write_text(json.dumps(value),encoding='utf-8')
            self.assertIsNone(compare(a,b)['metrics']['coverage']['delta'])
            render(b)
            self.assertTrue((b/'summary.md').exists())
            value['dataset_version']='v2'
            (b/'summary.json').write_text(json.dumps(value),encoding='utf-8')
            with self.assertRaises(ValueError): compare(a,b)

    def test_stale_review_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder); (p/'review').mkdir()
            (p/'review/q1.json').write_text(json.dumps({'raw_sha256':'old'}),encoding='utf-8')
            with self.assertRaises(ValueError):
                _seven_for_question({'id':'q1'}, {}, [], p)
