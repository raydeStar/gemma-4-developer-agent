import unittest
from e03_schema_render_probe import canonical_schema


class SchemaTests(unittest.TestCase):
    def test_nested_union_normalization_preserves_null_and_input(self):
        original = {"type": "OBJECT", "properties": {"start_line": {
            "any_of": [{"type": "INTEGER"}, {"type": "NULL"}], "nullable": True}}, "required": []}
        converted = canonical_schema(original)
        self.assertEqual(converted["properties"]["start_line"], {
            "anyOf": [{"type": "integer"}, {"type": "null"}], "nullable": True})
        self.assertEqual(original["type"], "OBJECT")
        self.assertIn("any_of", original["properties"]["start_line"])
        self.assertEqual(converted["required"], [])

    def test_property_names_and_enum_values_not_renamed(self):
        original = {"properties": {"any_of": {"type": "STRING", "enum": ["NULL", "INTEGER"]}}}
        result = canonical_schema(original)
        self.assertIn("any_of", result["properties"])
        self.assertEqual(result["properties"]["any_of"]["enum"], ["NULL", "INTEGER"])

    def test_conflicting_keywords_stop(self):
        with self.assertRaises(ValueError):
            canonical_schema({"any_of": [], "anyOf": []})


if __name__ == "__main__":
    unittest.main()
