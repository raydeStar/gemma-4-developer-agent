import unittest
from collection_patch_audit import hunk_counts


class FramingTests(unittest.TestCase):
    def test_valid_add_delete_and_no_newline_marker(self):
        rows=hunk_counts('diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n\\ No newline at end of file\n')
        self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]['counts_match'])
    def test_wrong_header_count_is_detected_without_source_text(self):
        rows=hunk_counts('@@ -1,2 +1,2 @@\n one\n+two\n')
        self.assertFalse(rows[0]['counts_match'])
        self.assertEqual((rows[0]['observed_old'],rows[0]['observed_new']),(1,2))
        self.assertNotIn('one',str(rows))
    def test_separate_files_and_zero_length_side(self):
        rows=hunk_counts('diff --git a/x b/x\n@@ -0,0 +1 @@\n+new\ndiff --git a/y b/y\n@@ -1 +0,0 @@\n-old\n')
        self.assertEqual(len(rows),2)
        self.assertTrue(all(row['counts_match'] for row in rows))


if __name__=='__main__':unittest.main(verbosity=2)
