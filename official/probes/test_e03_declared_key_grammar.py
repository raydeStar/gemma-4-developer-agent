import copy
import unittest

from e03_declared_key_grammar import declared_key_grammar


class DeclaredKeyTests(unittest.TestCase):
    def fixture(self):
        grammar = 'gemma4-dict ::= "{" old-members "}"\ngemma4-value ::= gemma4-dict | string\ntool-call ::= tool-read-file | tool-get-status\ntool-read-file ::= ("read_file") gemma4-dict\ntool-get-status ::= ("get_status") gemma4-dict\n'
        request = {'tools': [{'function': {'name': 'read_file', 'parameters': {
            'type': 'object', 'properties': {'filepath': {'type': 'string'}, 'start_line': {'type': 'integer'}}}}},
            {'function': {'name': 'get_status', 'parameters': {'type': 'object', 'properties': {}}}}]}
        return grammar, request

    def test_only_tool_dictionary_references_change(self):
        grammar, request = self.fixture()
        frozen = copy.deepcopy(request)
        candidate = declared_key_grammar(grammar, request)
        self.assertIn('gemma4-dict ::= "{" old-members "}"', candidate)
        self.assertIn('gemma4-value ::= gemma4-dict | string', candidate)
        self.assertIn('e03g-tool-read-file-key ::= "filepath" | "start_line"', candidate)
        self.assertIn('e03g-tool-get-status-dict ::= "{" space "}"', candidate)
        self.assertEqual(request, frozen)

    def test_unqualified_names_and_additional_properties_fail_closed(self):
        grammar, request = self.fixture()
        request['tools'][0]['function']['parameters']['additionalProperties'] = True
        with self.assertRaises(ValueError):
            declared_key_grammar(grammar, request)
        del request['tools'][0]['function']['parameters']['additionalProperties']
        request['tools'][0]['function']['parameters']['properties']['bad=name'] = {}
        with self.assertRaises(ValueError):
            declared_key_grammar(grammar, request)

    def test_rule_drift_double_application_and_unmapped_tools_rejected(self):
        grammar, request = self.fixture()
        for changed in (grammar.replace('("read_file")', '"read_file"'),
                        grammar + 'tool-extra ::= ("extra") gemma4-dict\n',
                        declared_key_grammar(grammar, request)):
            with self.assertRaises(ValueError):
                declared_key_grammar(changed, request)

    def test_declared_names_not_task_specific_constants(self):
        grammar, request = self.fixture()
        request['tools'][0]['function']['parameters']['properties'] = {'renamed_input': {'type': 'string'}}
        candidate = declared_key_grammar(grammar, request)
        self.assertIn('e03g-tool-read-file-key ::= "renamed_input"', candidate)
        self.assertNotIn('"start_line"', candidate)


if __name__ == '__main__':
    unittest.main()
