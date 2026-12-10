"""Synthetic source observations only; no training data or inference."""
import unittest
from convert_openhands import Converter, Skip


class CommandExitGuardTests(unittest.TestCase):
    def converter(self, strict=True):
        c = Converter({}, '', '', require_exit_codes=strict)
        c.root = '/workspace'
        return c

    def test_missing_exit_metadata_is_rejected_even_when_output_looks_successful(self):
        c = self.converter()
        for observation in ('', None, 'All tests passed', 'grep: fixture: No such file or directory'):
            with self.subTest(observation=observation):
                with self.assertRaisesRegex(Skip, 'exit code unverified'):
                    c.tool_result('execute_bash', {}, observation)

    def test_both_source_footer_formats_preserve_real_exit_codes(self):
        for footer in ('[The command completed with exit code {code}.]', '[Command finished with exit code {code}]'):
            for code in (0, 1, 2, -9):
                with self.subTest(footer=footer, code=code):
                    result = self.converter().tool_result('execute_bash', {}, 'fixture\n' + footer.format(code=code))
                    self.assertEqual(result['exit_code'], code)
                    self.assertEqual(result['status'], 'ok' if code == 0 else 'error')
                    self.assertEqual(result['stdout'], 'fixture')

    def test_unknown_footer_is_not_guessed_from_error_text(self):
        with self.assertRaisesRegex(Skip, 'exit code unverified'):
            self.converter().tool_result('execute_bash', {}, 'fixture\n[Process finished: 0]')

    def test_explicit_legacy_mode_reproduces_old_assumption(self):
        result = self.converter(strict=False).tool_result('execute_bash', {}, 'fixture without metadata')
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(result['status'], 'ok')


if __name__ == '__main__':
    unittest.main()
