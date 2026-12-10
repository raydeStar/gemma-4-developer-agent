"""Synthetic tests only: source retrieval, budgets, transport and no retry behavior."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from strict_proxy import Gate, Proxy, clean_request, split_thoughts, usage_cost

OUT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('locator_under_test', OUT/'locator_source.py')
locator = importlib.util.module_from_spec(spec); spec.loader.exec_module(locator)

class LocatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        subprocess.run(['git','init','-q',str(self.root)],check=True,capture_output=True)
        self.old_workspace = locator.workspace
        locator.workspace = lambda:str(self.root.resolve())
    def tearDown(self):
        locator.workspace = self.old_workspace; self.tmp.cleanup()
    def add(self,path,source):
        p = self.root/path; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(source,encoding='utf-8',newline='')
        subprocess.run(['git','-C',str(self.root),'add','--',path],check=True,capture_output=True)
        return p
    def output(self,terms):
        before = {str(p):p.read_bytes() for p in self.root.rglob('*.py') if not p.is_symlink()}
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream): locator.main(terms)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob('*.py') if not p.is_symlink()})
        text = stream.getvalue(); self.assertLessEqual(len(text),4800)
        return text
    def test_complete_decorated_async_nested_source(self):
        source = '@decorator\nasync def frobnicate(value):\n    def nested_marker():\n        return value + 1\n    return nested_marker()\n'
        self.add('widget.py',source)
        out = self.output(['frobnicate'])
        self.assertIn(source,out); self.assertIn('L1-5',out)
        self.assertIn('    def nested_marker():\n        return value + 1\n',self.output(['nested_marker']))
    def test_oversized_range_only_no_partial_body(self):
        self.add('big.py','def large_widget():\n'+''.join('    x = '+repr('z'*100)+'\n' for _ in range(150))+'    return x\n')
        out = self.output(['large_widget'])
        self.assertIn('RANGE_ONLY',out); self.assertNotIn('    x =',out)
    def test_no_hits_and_non_python(self):
        self.add('README.md','widget_marker is explained here.\n')
        self.assertIn('widget_marker',self.output(['widget_marker']))
        self.assertIn('NO_HITS',self.output(['absent_symbol']))
    def test_external_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other)/'outside.py'; outside.write_text('secret_symbol = 1\n')
            try: (self.root/'escape.py').symlink_to(outside)
            except OSError: self.skipTest('Host does not permit symlinks; run this test under WSL')
            subprocess.run(['git','-C',str(self.root),'add','escape.py'],check=True,capture_output=True)
            self.assertNotIn('secret_symbol = 1',self.output(['secret_symbol']))

class BudgetTests(unittest.TestCase):
    def request(self): return {'messages':[{'role':'user','content':'synthetic'}],'max_tokens':8192}
    def test_cost_reservation_precedes_request(self):
        g=Gate(0.0001,8,time.time()+60)
        with self.assertRaises(RuntimeError):g.reserve(self.request())
        self.assertEqual(g.calls,0)
    def test_request_count_and_absolute_deadline(self):
        g=Gate(1,1,time.time()+60); g.reserve(self.request())
        with self.assertRaises(RuntimeError):g.reserve(self.request())
        g=Gate(1,8,time.time()-1)
        with self.assertRaises(RuntimeError):g.reserve(self.request())
        self.assertEqual(g.calls,0)
    def test_missing_cost_stops_subsequent_request(self):
        g=Gate(1,8,time.time()+60); b=g.reserve(self.request())
        with self.assertRaises(ValueError):g.settle({'usage':{}},b)
        with self.assertRaises(RuntimeError):g.reserve(self.request())
    def test_raw_thoughts_and_native_tool_calls_survive(self):
        raw={'choices':[{'message':{'content':'<think>synthetic reasoning</think>done','tool_calls':[{'id':'1','function':{'name':'read_file','arguments':'{}'}}]}}]}
        out=split_thoughts(raw)
        self.assertEqual(out['choices'][0]['message']['reasoning_content'],'synthetic reasoning')
        self.assertEqual(out['choices'][0]['message']['tool_calls'],raw['choices'][0]['message']['tool_calls'])
        self.assertIn('<think>',raw['choices'][0]['message']['content'])
    def test_request_does_not_change_input_or_preserve_unsupported_sampling(self):
        body={**self.request(),'temperature':0.2,'top_p':0.95,'stream':True}
        out=clean_request(body,'kaggle')
        self.assertNotIn('temperature',out); self.assertNotIn('top_p',out)
        self.assertEqual(body['temperature'],0.2);self.assertFalse(out['stream'])
    def test_no_retry_after_upstream_error(self):
        seen=[]
        class ErrorHandler(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                seen.append(1);self.send_response(503);self.end_headers();self.wfile.write(b'failure')
        server=ThreadingHTTPServer(('127.0.0.1',0),ErrorHandler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        with tempfile.TemporaryDirectory() as out:
            proxy=Proxy(f'http://127.0.0.1:{server.server_port}/chat/completions','synthetic','kaggle',out,1,8,time.time()+60)
            url=proxy.start()+'/chat/completions'
            for _ in range(2):
                with self.assertRaises(Exception):urllib.request.urlopen(urllib.request.Request(url,data=json.dumps(self.request()).encode()),timeout=5)
            proxy.close()
        server.shutdown();server.server_close();thread.join()
        self.assertEqual(len(seen),1)

if __name__ == '__main__': unittest.main(verbosity=2)
