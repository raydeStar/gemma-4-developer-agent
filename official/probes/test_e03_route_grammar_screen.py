import copy
import unittest

from e03_route_grammar_screen import LiteralParser, inspect_raw, native_request, setting_differences


class GrammarScreenTests(unittest.TestCase):
    def request(self):
        return {'tools': [{'function': {'name': 'read_file', 'parameters': {
            'required': ['filepath'], 'properties': {'filepath': {'type': 'string'},
            'start_line': {'any_of': [{'type': 'INTEGER'}, {'type': 'NULL'}], 'nullable': True}}}}}]}

    def test_native_arms_differ_only_in_grammar(self):
        settings = {'grammar': 'test-grammar', 'grammar_lazy': True, 'seed': 3,
                    'chat_format': 'gemma4', 'preserved_tokens': [1], 'speculative.types': 'draft-mtp'}
        saved = copy.deepcopy(settings)
        on = native_request(settings, [2, 3], ['<|tool_call>'], 17, True)
        off = native_request(settings, [2, 3], ['<|tool_call>'], 17, False)
        self.assertEqual({key for key in on if on[key] != off[key]}, {'grammar'})
        self.assertEqual(settings, saved)
        self.assertNotIn('chat_format', on)

    def test_settings_detect_sampler_and_speculative_drift(self):
        expected = {'seed': 17, 'grammar': 'g', 'top_k': 64, 'chat_format': 'gemma4', 'speculative.types': 'draft-mtp'}
        actual = {**expected, 'grammar': '', 'chat_format': 'generic'}
        self.assertEqual(setting_differences(expected, actual, 17, False), {})
        actual['top_k'] = 40
        self.assertIn('top_k', setting_differences(expected, actual, 17, False))
        actual['speculative.types'] = 'none'
        self.assertIn('speculative.types', setting_differences(expected, actual, 17, False))

    def test_closed_scalar_call(self):
        for value in ('164', 'null'):
            text = '<|tool_call>call:read_file{filepath:<|"|>test.py<|"|>,start_line:' + value + '}<tool_call|>'
            self.assertTrue(inspect_raw(text, self.request())['valid_subset'])

    def test_partial_metadata_and_unknown_fields_rejected(self):
        for text in ('<|tool_call>call:read_file{filepath:<|"|>test.py<|"|>,start_line=164,end_line=180',
                     '<|tool_call>call:read_file{filepath:<|"|>test.py<|"|>,total_lines:499}<tool_call|>',
                     '<|tool_call>call:read_file{filepath:<|"|>test.py<|"|>,start_line:<|"|>164<|"|>}<tool_call|>'):
            self.assertFalse(inspect_raw(text, self.request())['valid_subset'])

    def test_no_call_missing_required_and_duplicates_rejected(self):
        for text in ('Done.', '<|tool_call>call:read_file{}<tool_call|>',
                     '<|tool_call>call:read_file{filepath:<|"|>a<|"|>,filepath:<|"|>b<|"|>}<tool_call|>'):
            self.assertFalse(inspect_raw(text, self.request())['valid_subset'])

    def test_nested_literal_subset_and_crlf_preserved(self):
        parser = LiteralParser('{x:[1,true,null,{s:<|"|>a\r\nb<|"|>}]}')
        self.assertEqual(parser.value(), {'x': [1, True, None, {'s': 'a\r\nb'}]})


if __name__ == '__main__':
    unittest.main()
