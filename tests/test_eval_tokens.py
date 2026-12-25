import unittest
from eval.tokens import aggregate

class TokenTests(unittest.TestCase):
    def test_cache_is_not_added_twice(self):
        value=aggregate([{'status':'success','input_tokens':100,'output_tokens':20,'cached_input_tokens':40,'total_tokens':120}])
        self.assertEqual(value['value'],120)
        self.assertEqual(value['known_tokens']['cached_input_tokens'],40)
    def test_missing_and_failed_usage_are_partial(self):
        value=aggregate([{'status':'success','input_tokens':100,'output_tokens':20},{'status':'failed'}])
        self.assertEqual(value['status'],'partial')
        self.assertIsNone(value['value'])
        self.assertEqual(value['known_tokens']['total_tokens'],120)
    def test_no_logs_not_zero(self):
        self.assertEqual(aggregate([])['status'],'unavailable')
        self.assertIsNone(aggregate([])['value'])
