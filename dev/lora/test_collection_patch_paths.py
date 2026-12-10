import unittest
from collection_patch_paths import patch_sections,reference_without_tests,safe_path


def simple(path):
    return f'diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-old\n+new\n'


class GitPathTests(unittest.TestCase):
    def test_unquoted_spaces_preserve_exact_name_and_body(self):
        body=simple('source with spaces.py')
        self.assertEqual(patch_sections(body),[(['source with spaces.py']*2,body)])

    def test_rename_from_test_is_excluded_even_when_destination_is_source(self):
        body=('diff --git a/tests/test with spaces.py b/source with spaces.py\nsimilarity index 100%\n'
              'rename from tests/test with spaces.py\nrename to source with spaces.py\n')
        self.assertEqual(patch_sections(body)[0][0],['tests/test with spaces.py','source with spaces.py'])
        kept,counts=reference_without_tests(body,'',['tests/test with spaces.py::test_one'])
        self.assertEqual(kept,'');self.assertEqual(counts['excluded_test_sections'],1)

    def test_git_c_quoted_tabs_and_octal_utf8_are_decoded(self):
        for encoded,expected in [('source\\tfile.py','source\tfile.py'),('caf\\303\\251.py','café.py')]:
            body=f'diff --git "a/{encoded}" "b/{encoded}"\n--- "a/{encoded}"\n+++ "b/{encoded}"\n@@ -1 +1 @@\n-old\n+new\n'
            with self.subTest(encoded=encoded):
                self.assertEqual(patch_sections(body)[0][0],[expected,expected])

    def test_unsafe_path_metadata_is_rejected(self):
        for path in ('../escape','.git/config','.Git/config','/absolute','a//b','C:/drive','a/./b','back\\slash'):
            with self.subTest(path=path),self.assertRaises(ValueError):safe_path(path)
        for path in ('../escape','.git/config'):
            with self.subTest(patch_path=path),self.assertRaises(ValueError):patch_sections(simple(path))

    def test_add_delete_and_copy_keep_both_protected_path_roles(self):
        added='diff --git a/new file.py b/new file.py\nnew file mode 100644\n--- /dev/null\n+++ b/new file.py\n@@ -0,0 +1 @@\n+new\n'
        deleted='diff --git a/old file.py b/old file.py\ndeleted file mode 100644\n--- a/old file.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-old\n'
        copied='diff --git a/test old.py b/source new.py\nsimilarity index 100%\ncopy from test old.py\ncopy to source new.py\n'
        self.assertEqual(patch_sections(added)[0][0],['new file.py']*2)
        self.assertEqual(patch_sections(deleted)[0][0],['old file.py']*2)
        self.assertEqual(patch_sections(copied)[0][0],['test old.py','source new.py'])
        kept,_=reference_without_tests(copied,'',['test old.py::test_one'])
        self.assertEqual(kept,'')

    def test_malformed_hunks_and_unframed_text_do_not_get_repaired(self):
        for body in (simple('source.py').replace('@@ -1 +1 @@','@@ -1,2 +1,2 @@'),
                     'unframed\n'+simple('source.py')):
            with self.assertRaises(ValueError):patch_sections(body)

    def test_test_patch_paths_and_named_tests_protect_both_files(self):
        reference=simple('source.py')+simple('tests/test one.py')+simple('tests/new.py')
        kept,counts=reference_without_tests(reference,simple('tests/new.py'),['tests/test one.py::test_one'])
        self.assertEqual(kept,simple('source.py'))
        self.assertEqual(counts['excluded_test_sections'],2)


if __name__=='__main__':unittest.main(verbosity=2)
