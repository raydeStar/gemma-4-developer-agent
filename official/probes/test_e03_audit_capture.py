import unittest
from e03_audit_capture import inspect_response


class EnvelopeAuditTests(unittest.TestCase):
    def response(self, arguments):
        return {"choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [
            {"function": {"name": "read_file", "arguments": arguments}}]}}]}

    def test_same_json_contract_accepts_valid_arguments(self):
        request = {"tools": [{"function": {"name": "read_file", "parameters": {"required": ["filepath"]}}}]}
        row = inspect_response(self.response('{"filepath":"a.py"}'), request)[0]
        self.assertTrue(row["json_valid"])
        self.assertEqual(row["missing_required"], [])
        self.assertEqual(row["filepath_marker_leakage"], [])

    def test_malformed_server_arguments_are_detected(self):
        row = inspect_response(self.response('{"filepath":"unterminated'), {})[0]
        self.assertFalse(row["json_valid"])
        self.assertEqual(row["error_type"], "JSONDecodeError")

    def test_parseable_marker_path_is_not_called_clean(self):
        row = inspect_response(self.response('{"filepath":"a<|channel>thought.py"}'), {})[0]
        self.assertTrue(row["json_valid"])
        self.assertEqual(row["filepath_marker_leakage"], ["filepath"])


if __name__ == "__main__":
    unittest.main()
