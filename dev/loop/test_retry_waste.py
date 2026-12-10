"""Synthetic metrics and cutoff checks, including normal failed test commands."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).parent))
from retry_waste import analyze, messages_through, run_metadata


def step(arguments,observation,tool='edit_file',message='thought'):
    return {'source':'agent','message':message,'tool_calls':[{'function_name':tool,'arguments':arguments,'tool_call_id':message}],
            'observation':{'content':json.dumps(observation)}}


class RetryWasteTests(unittest.TestCase):
    def test_missing_parameter_without_status_counts(self):
        error={'error':'mandatory input parameters are not present: old_string'}
        steps=[step({'filepath':'a','new_string':'b'},error),step({'new_string':'b','filepath':'a'},error),step({'filepath':'a','new_string':'b'},error)]
        row,_=analyze({'steps':steps})
        self.assertEqual(row['tools']['edit_file']['rejected'],3)
        self.assertEqual((row['spiral_failed_calls'],row['wasted_retry_calls']),(3,2))

    def test_intervening_success_or_different_arguments_breaks_spiral(self):
        error={'status':'error'}
        row,_=analyze({'steps':[step({'x':'a'},error),step({'x':'a'},error),step({'x':'a'},{'status':'ok'}),
                                step({'x':'a'},error),step({'x':'b'},error),step({'x':'a'},error)]})
        self.assertFalse(row['has_spiral'])

    def test_failed_test_command_is_not_invocation_rejection(self):
        row,_=analyze({'steps':[step({'command':'pytest'},{'status':'ok','exit_code':1},'run_command')]})
        self.assertEqual(row['tools']['run_command']['failed'],1)
        self.assertEqual(row['tools']['run_command']['rejected'],0)

    def test_missing_observation_not_assumed_error(self):
        st=step({},{});st['observation']=None
        row,_=analyze({'steps':[st,st,st]})
        self.assertEqual(row['tools']['edit_file']['unknown'],3)
        self.assertFalse(row['has_spiral'])

    def test_cutoff_keeps_error_and_excludes_future(self):
        trace={'steps':[{'source':'system','message':'system'}, {'source':'user','message':'fix'},
                        step({}, {'error':'mandatory input parameters are not present: old_string'},message='first'),
                        step({'old_string':'FUTURE_SECRET'},{'status':'ok'},message='future')]}
        messages=messages_through(trace,2)
        self.assertEqual(messages[-1]['role'],'tool')
        self.assertNotIn('FUTURE_SECRET',json.dumps(messages))
        self.assertEqual(messages[-1]['tool_call_id'],messages[-2]['tool_calls'][0]['id'])

    def test_local_result_verdict(self):
        with tempfile.TemporaryDirectory() as directory:
            group=Path(directory)/'local-run'/'standard';(group/'traces').mkdir(parents=True)
            (group/'task_results.jsonl').write_text(json.dumps({'instance_id':'demo_1','resolved':True})+'\n')
            meta=run_metadata(group/'traces/trace_demo_1.json','demo_1')
            self.assertTrue(meta['resolved'])


if __name__=='__main__':unittest.main()
