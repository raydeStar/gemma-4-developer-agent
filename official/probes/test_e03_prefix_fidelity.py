import unittest

from e03_prefix_fidelity import display_difference


class PrefixFidelityTests(unittest.TestCase):
    def test_punctuation_cleanup_explains_display_not_input(self):
        original = 'grep -r "x" .\r\nA , B !'
        result = display_difference(original, '<bos>grep -r "x".\r\nA, B!')
        self.assertTrue(result['bos_plus_punctuation_cleanup_matches'])
        self.assertEqual(result['removed_spaces_before_punctuation'], 3)
        self.assertEqual(result['rendered_cr_count'], 1)
        self.assertEqual(result['displayed_cr_count'], 1)
        self.assertIn('"x" .', original)

    def test_unexplained_mutation_not_qualified(self):
        self.assertFalse(display_difference('a .', '<bos>b.')['bos_plus_punctuation_cleanup_matches'])


if __name__ == '__main__':
    unittest.main()
