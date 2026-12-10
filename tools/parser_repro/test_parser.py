"""Regression evidence for the extracted artifact, not a patch to vLLM."""
import ast
import hashlib
import json
from pathlib import Path
import sys
import unittest
import zipfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from extracted_parser import _parse_gemma4_args, _parse_gemma4_value
from reproduce import DELIM, PATTERNS, run_case


class ParserTests(unittest.TestCase):
    def test_verbatim_functions(self):
        receipt=json.loads((HERE/'extraction.json').read_text())
        source=(HERE/'extracted_parser.py').read_text(encoding='utf-8')
        nodes={n.name:ast.get_source_segment(source,n) for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)}
        for name,sha in receipt['functions'].items():
            self.assertEqual(hashlib.sha256(nodes[name].encode()).hexdigest(),sha)

    def test_special_tokens_preserve_code(self):
        for name,value in PATTERNS.items():
            if name=='literal-delimiter':continue
            self.assertEqual(_parse_gemma4_args('old_string:'+DELIM+value+DELIM),{'old_string':value},name)

    def test_json_closing_brace_swallows_following_key(self):
        parsed=_parse_gemma4_args('new_string:"return {x: 1}",old_string:"before"')
        self.assertNotIn('old_string',parsed)
        self.assertIn('}",old_string',parsed)

    def test_colon_alone_does_not_split_but_json_quotes_remain(self):
        self.assertEqual(_parse_gemma4_args('old_string:"x: y"'),{'old_string':'"x: y"'})

    def test_malformed_array_is_bounded_by_supervisor(self):
        result=run_case({'function':'args','raw':'args:[`["a", "b"]`]','expected':None})
        self.assertEqual(result['status'],'TIMEOUT')

    def test_primitive_values(self):
        for source,value in [('true',True),('false',False),('null',None),('42',42),('1.5',1.5)]:
            self.assertEqual(_parse_gemma4_value(source),value)


if __name__=='__main__':unittest.main()
