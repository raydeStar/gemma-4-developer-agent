import copy
import unittest
from e03_nullable_scalar_screen import project_request


class ProjectionTests(unittest.TestCase):
    def fixture(self):
        union = {"any_of": [{"type": "INTEGER"}, {"type": "NULL"}], "nullable": True}
        return {"messages": [{"role": "user", "content": "unchanged"}], "tools": [
            {"function": {"name": "read_file", "description": "unchanged", "parameters": {
                "type": "object", "required": ["filepath"], "properties": {
                    "filepath": {"type": "string"}, "start_line": copy.deepcopy(union),
                    "end_line": copy.deepcopy(union)}}}}]}

    def test_only_two_fields_change_and_input_is_preserved(self):
        original = self.fixture()
        projected = project_request(original)
        self.assertEqual(projected["messages"], original["messages"])
        func = projected["tools"][0]["function"]
        self.assertEqual(func["parameters"]["required"], ["filepath"])
        self.assertEqual(func["parameters"]["properties"]["start_line"], {"type": "integer", "nullable": True})
        self.assertIn("any_of", original["tools"][0]["function"]["parameters"]["properties"]["start_line"])

    def test_extra_union_constraints_fail_closed(self):
        original = self.fixture()
        original["tools"][0]["function"]["parameters"]["properties"]["start_line"]["any_of"][0]["minimum"] = 1
        with self.assertRaises(ValueError):
            project_request(original)


if __name__ == "__main__":
    unittest.main()
