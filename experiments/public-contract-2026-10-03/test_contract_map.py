"""Synthetic checks for the new public-case coverage measurements."""
import unittest
from map_contracts import call_features


class ContractMapChecks(unittest.TestCase):
    def test_group_import_alias_is_counted_as_constructor(self):
        facts = call_features("from rich.console import Group as G\nG()")
        self.assertTrue(facts["possible_group_constructor"])

    def test_comment_or_string_does_not_count_as_group_constructor(self):
        facts = call_features("# Group()\nprint('Group()')")
        self.assertFalse(facts["possible_group_constructor"])

    def test_ansi_character_is_distinct_from_literal_escape_label(self):
        actual = call_features("print('\\x1b')")
        escaped = call_features("print('\\\\x1b')")
        self.assertTrue(actual["contains_ansi_escape_literal"])
        self.assertFalse(escaped["contains_ansi_escape_literal"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
