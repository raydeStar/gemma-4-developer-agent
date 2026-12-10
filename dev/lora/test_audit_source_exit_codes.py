import unittest
from audit_source_exit_codes import classify_match, signature, source_header


class SourceProvenanceTests(unittest.TestCase):
    def test_header_does_not_parse_a_source_body(self):
        line = b'{"trajectory_id":"id", "instance_id":"task", "repo":"example/repo", "trajectory":UNREADABLE_BODY}'
        self.assertEqual(source_header(line)['trajectory_id'], 'id')
        with self.assertRaisesRegex(ValueError, 'layout'):
            source_header(b'{"other":"data"}')

    def test_ambiguous_provenance_is_not_promoted_to_known(self):
        self.assertEqual(classify_match([]), 'unmatched_source_command')
        self.assertEqual(classify_match(['explicit_recognized_exit_footer'] * 2), 'explicit_recognized_exit_footer')
        self.assertEqual(classify_match(['explicit_recognized_exit_footer', 'missing_recognized_exit_footer']),
                         'ambiguous_source_provenance')

    def test_match_ignores_only_noncore_metadata(self):
        obs = dict(status='ok', exit_code=0, stdout='fixture', stderr='')
        self.assertEqual(signature('echo fixture', obs), signature('echo fixture', dict(obs, budget_warning='fixture')))
        self.assertNotEqual(signature('echo fixture', obs), signature('echo fixture', dict(obs, exit_code=1)))
        self.assertNotEqual(signature('echo fixture', obs), signature('echo different', obs))


if __name__ == '__main__':
    unittest.main()
