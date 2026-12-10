"""Synthetic admission checks: infrastructure failure must never count as a useful task."""
from copy import deepcopy
import unittest
from validate import qualifies


def receipt(arm):
    return {'resolved':arm=='gold','test_exit_code':0 if arm=='gold' else 1,
            'wall_seconds':2,'process_wall_seconds':3,'error_message':None,
            'commands':[{'command':'python3 -s -m pytest tests/test_synthetic.py',
                         'tests':3,'failures':0 if arm=='gold' else 1,'errors':0,'skipped':0}]}


class AdmissionTests(unittest.TestCase):
    def test_real_pass_and_assertion_failure(self):
        self.assertTrue(qualifies(receipt('gold'),'gold'))
        self.assertTrue(qualifies(receipt('empty'),'empty'))

    def test_empty_crash_collection_error_or_timeout_rejected(self):
        for exit_code in [-1,2,3,4,5,124,137]:
            row=receipt('empty');row['test_exit_code']=exit_code
            self.assertFalse(qualifies(row,'empty'))
        for field in ['errors','failures']:
            row=receipt('empty');row['commands'][0][field]=1 if field=='errors' else 0
            self.assertFalse(qualifies(row,'empty'))
        row=receipt('empty');row['process_wall_seconds']=300
        self.assertFalse(qualifies(row,'empty'))

    def test_false_positive_gold_rejected(self):
        for field,value in [('resolved',False),('test_exit_code',1),('process_wall_seconds',300)]:
            row=receipt('gold');row[field]=value
            self.assertFalse(qualifies(row,'gold'))
        row=receipt('gold');row['commands'][0]['tests']=0
        self.assertFalse(qualifies(row,'gold'))


if __name__=='__main__':
    unittest.main()
