"""Synthetic gate cases: denominator honesty costs less than a flattering chart."""
import copy
import unittest
from readout import SCHEDULE,gate,stable

def rows():
    return [{'task':t,'arm':a,'state':('FAIL' if t=='click_2397' and a=='control' else 'PASS'),
             'agent_seconds':10,'physical_model_calls':4,'output_tokens':100,'locator_before_edit':True,'protocol_errors':0,'transport_errors':0} for t,a in SCHEDULE]

class Tests(unittest.TestCase):
    def test_valid_win_and_exact_repeat(self):
        r=rows();self.assertTrue(gate(r)['pass']);self.assertTrue(stable(r,r)['earns_runtime_confirmation'])
    def test_incomplete_and_duplicate_not_complete(self):
        r=rows();self.assertFalse(gate(r[:-1])['pass']);self.assertFalse(gate(r[:-1]+[r[0]])['complete'])
        self.assertFalse(gate(list(reversed(r)))['complete'])
    def test_single_pair_cost_regression_cannot_hide_in_average(self):
        r=rows();next(x for x in r if x['task']=='werkzeug_2692' and x['arm']=='candidate')['output_tokens']=150
        verdict=gate(r)
        self.assertLess(verdict['joint_solve_cost_ratios']['output_tokens'],1.25)
        self.assertFalse(verdict['pass'])
    def test_losses_protocol_and_control_regression_block(self):
        for field,value in [('state','FAIL'),('protocol_errors',1),('transport_errors',1)]:
            r=rows();next(x for x in r if x['task']=='werkzeug_2692' and x['arm']=='candidate')[field]=value
            self.assertFalse(gate(r)['pass'])
    def test_cost_and_absent_mechanism_block(self):
        r=rows()
        for x in r:
            if x['arm']=='candidate':x['output_tokens']=126
        self.assertFalse(gate(r)['pass'])
        r=rows();next(x for x in r if x['task']=='click_2397' and x['arm']=='candidate')['locator_before_edit']=False
        self.assertFalse(gate(r)['pass'])
    def test_no_stable_win_no_confirmation(self):
        a=rows();b=rows()
        for x in b:
            if x['task']=='click_2397':x['state']='PASS'
            if x['task']=='cfn-lint_3947' and x['arm']=='control':x['state']='FAIL'
        self.assertFalse(stable(a,b)['earns_runtime_confirmation'])

if __name__=='__main__':unittest.main(verbosity=2)
