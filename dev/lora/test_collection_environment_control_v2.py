import json
from pathlib import Path
import tempfile
import unittest

from collection_environment_control_v2 import ensure_unattempted,reference_without_tests
from test_collection_environment_control import patch


class FrozenRosterTests(unittest.TestCase):
    def test_old_or_failed_attempt_forbids_retry_but_untouched_task_is_allowed(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            old=root/'old-layout'
            old.mkdir()
            (old/'execution-start.json').write_text('{}')
            (old/'plan.json').write_text(json.dumps({'instance_id':'previous_task'}))
            (old/'failure.json').write_text(json.dumps({'created_containers':[]}))
            with self.assertRaisesRegex(ValueError,'automatic retry forbidden'):
                ensure_unattempted('previous_task',root)
            ensure_unattempted('untouched_task',root)

    def test_missing_prior_plan_is_not_treated_as_unattempted(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'execution-start.json').write_text('{}')
            with self.assertRaises(FileNotFoundError):
                ensure_unattempted('task',root)

    def test_test_file_filter_is_unchanged(self):
        reference=patch('source.py')+patch('tests/test_behavior.py')
        filtered,counts=reference_without_tests(reference,'',['tests/test_behavior.py::test_behavior'])
        self.assertEqual(filtered,patch('source.py'))
        self.assertEqual(counts['excluded_test_sections'],1)


if __name__=='__main__':unittest.main(verbosity=2)
