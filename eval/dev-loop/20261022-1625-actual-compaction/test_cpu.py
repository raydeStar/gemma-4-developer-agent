import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from common import OUT, ROOT, save
from diagnostic import FIX
from prepare import FILES
from strict_proxy import Gate
from long_proxy import Counter


class CpuTests(unittest.TestCase):
    def test_counter_counts_ids_not_mapping_keys(self):
        counter=Counter()
        short=counter.count({'messages':[{'role':'user','content':'Read the implementation and retain its exact lines.'}]})
        long=counter.count({'messages':[{'role':'user','content':'Read the implementation and retain its exact lines. ' * 100}]})
        self.assertGreater(short,5)
        self.assertGreater(long,short*10)

    def test_fixture_baseline_and_repair(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for name,text in FILES.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
            before={name:(root/name).read_bytes() for name in ['advisory.py','tests/test_delivery.py']}
            baseline=subprocess.run([sys.executable,'-m','pytest','tests/test_delivery.py','-q'],cwd=root,capture_output=True,text=True)
            self.assertEqual(baseline.returncode,1,baseline.stdout+baseline.stderr)
            self.assertIn('5 failed, 1 passed',baseline.stdout)
            edit=subprocess.run(['bash','--noprofile','--norc'],input=FIX,cwd=root,capture_output=True,text=True)
            self.assertEqual(edit.returncode,0,edit.stderr)
            fixed=subprocess.run([sys.executable,'-m','pytest','tests/test_delivery.py','-q'],cwd=root,capture_output=True,text=True)
            self.assertEqual(fixed.returncode,0,fixed.stdout+fixed.stderr)
            self.assertIn('6 passed',fixed.stdout)
            for name,data in before.items(): self.assertEqual((root/name).read_bytes(),data)

    def test_real_compactor_formatter_omits_tool_body(self):
        from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
        from google.adk.events.event import Event
        from google.genai import types
        events=[Event(author='user',content=types.Content(role='user',parts=[types.Part(text='Keep the specified behavior.')])),
                Event(author='swe_agent',content=types.Content(role='model',parts=[types.Part(function_call=types.FunctionCall(name='read_file',args={'filepath':'packets.py'},id='read-1'))])),
                Event(author='user',content=types.Content(role='user',parts=[types.Part(function_response=types.FunctionResponse(name='read_file',response={'content':FILES['packets.py']},id='read-1'))]))]
        formatted=LlmEventSummarizer(llm=None)._format_events_for_prompt(events)
        self.assertIn('Keep the specified behavior.',formatted)
        self.assertNotIn('joined = separator.join',formatted)

    def test_budget_and_stop(self):
        gate=Gate(0,12,time.time()+60,'local')
        for _ in range(12): gate.reserve({'max_tokens':8192})
        with self.assertRaises(RuntimeError): gate.reserve({'max_tokens':8192})
        gate.failed='STOP_NO_RETRY'
        with self.assertRaises(RuntimeError): gate.reserve({'max_tokens':8192})
        self.assertEqual(gate.calls,12)

    def test_fixture_source_boundaries(self):
        for name in FILES:
            self.assertFalse(Path(name).is_absolute())
            self.assertNotIn('..',Path(name).parts)
        self.assertLess(len(FILES['packets.py']),5000)
        self.assertLess(len(FILES['channels.py']),5000)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    save(OUT/'cpu-unit-results-v2.json',{'ready':result.wasSuccessful(),'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'inference_calls':0})
    raise SystemExit(0 if result.wasSuccessful() else 1)
