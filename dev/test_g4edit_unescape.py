"""CPU checks for v5d's g4edit unescaped fallback (sanity12-v5c: 11/15 failed edits were over-escaped)."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('g4edit', ROOT / 'submissions/v5d-heredit2/skills/g4-edit/scripts/g4edit.py')
g4 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g4)
BS = '\\'


class UnescapeTests(unittest.TestCase):
    def test_doubled_backslash_regex_line_applies_unescaped(self):
        lines = ['    url = re.compile(', "        r'(?:/?|[/?]" + BS + "S+)$',", '    )']
        search = ["        r'(?:/?|[/?]" + BS * 2 + "S+)$',"]
        replace = ["        r'(?:/?|[/?]" + BS * 2 + "S+)" + BS * 2 + "Z',"]
        new, how, _ = g4.apply_block(lines, search, replace, 1)
        self.assertEqual(how, 'unescaped')
        self.assertEqual(new[1], "        r'(?:/?|[/?]" + BS + "S+)" + BS + "Z',")

    def test_escaped_quotes_apply_unescaped(self):
        lines = ['msg = "hello"']
        new, how, _ = g4.apply_block(lines, ['msg = ' + BS + '"hello' + BS + '"'], ['msg = ' + BS + '"bye' + BS + '"'], 1)
        self.assertEqual((how, new), ('unescaped', ['msg = "bye"']))

    def test_genuine_double_backslash_matches_exactly_first(self):
        lines = ["s = 'a" + BS * 2 + "b'"]
        new, how, _ = g4.apply_block(lines, ["s = 'a" + BS * 2 + "b'"], ["s = 'c" + BS * 2 + "d'"], 1)
        self.assertEqual((how, new), ('exact', ["s = 'c" + BS * 2 + "d'"]))

    def test_no_match_still_not_applied(self):
        with self.assertRaises(g4.NotApplied):
            g4.apply_block(['x = 1'], ['y = ' + BS * 2 + 'n'], ['y = 2'], 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
