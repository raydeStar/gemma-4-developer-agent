import unittest
from collection_environment_control import patch_sections,reference_without_tests


def patch(path,text='change'):
    return 'diff --git a/'+path+' b/'+path+'\n--- a/'+path+'\n+++ b/'+path+'\n@@ -1 +1 @@\n-old\n+'+text+'\n'


class ControlTests(unittest.TestCase):
    def test_reference_separates_exact_evaluation_files_and_retains_source(self):
        reference=patch('src/code.py')+patch('tests/test_a.py')+patch('new_test.py')
        filtered,counts=reference_without_tests(reference,patch('new_test.py'),['tests/test_a.py::test_it'])
        self.assertEqual(filtered,patch('src/code.py'))
        self.assertEqual(counts['excluded_test_sections'],2)
    def test_renames_touching_test_files_are_not_kept(self):
        reference='diff --git a/tests/test_a.py b/copied.py\nsimilarity index 100%\nrename from tests/test_a.py\nrename to copied.py\n'
        filtered,_=reference_without_tests(reference,'',['tests/test_a.py::test_it'])
        self.assertEqual(filtered,'')
    def test_unsafe_or_unframed_patch_is_rejected(self):
        for text in (patch('../outside'),patch('.git/config'),'unframed\n'+patch('source.py')):
            with self.assertRaises(ValueError):patch_sections(text)


if __name__=='__main__':unittest.main(verbosity=2)
