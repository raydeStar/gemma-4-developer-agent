import tempfile
import unittest
from pathlib import Path
from collection_patch_audit_r2 import parse_with_git


class GitParseTests(unittest.TestCase):
    def test_installed_git_parses_valid_patch_without_a_repository(self):
        body=b'diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n'
        with tempfile.TemporaryDirectory() as folder:
            result=parse_with_git(body,folder)
            self.assertEqual(result['state'],'PARSES')
            self.assertEqual(list(Path(folder).iterdir()),[])

    def test_incomplete_hunk_is_rejected(self):
        body=b'diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1,2 +1,2 @@\n-old\n+new\n'
        with tempfile.TemporaryDirectory() as folder:
            result=parse_with_git(body,folder)
            self.assertEqual(result['state'],'REJECTED')
            self.assertIn(b'corrupt patch',result['stderr'])

    def test_empty_patch_needs_no_unsupported_allow_empty_option(self):
        result=parse_with_git(b'','/nonexistent-not-used')
        self.assertEqual(result['state'],'EMPTY_PATCH')
        self.assertFalse(result['invoked'])


if __name__=='__main__':unittest.main(verbosity=2)
