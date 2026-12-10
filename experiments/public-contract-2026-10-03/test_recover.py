"""Synthetic CPU checks run before any public-body capture."""
import unittest
from unittest.mock import patch

from recover import eligible_metadata, recover_issue, sanitize


class RecoveryContracts(unittest.TestCase):
    def test_fenced_and_unclosed_code_never_reaches_prose(self):
        for text in ["Expected behavior\n```python\nSECRET_CODE\n```", "Expected behavior\n~~~\nSECRET_CODE"]:
            result = sanitize(text)
            self.assertNotIn("SECRET_CODE", result["prose"])
            self.assertIn("Expected behavior", result["prose"])

    def test_inline_indented_and_html_code_removed(self):
        result = sanitize("Expected `SECRET_INLINE`\n    SECRET_INDENT\n<pre>SECRET_HTML</pre>")
        self.assertNotIn("SECRET", result["prose"])

    def test_comments_and_media_removed(self):
        result = sanitize("Expected behavior <!--SECRET_COMMENT--> ![SECRET_IMAGE](https://example.test/image) <img src='SECRET_HTML_IMAGE'>")
        self.assertNotIn("SECRET", result["prose"])

    def test_external_patch_links_and_proposed_solution_paragraph_removed(self):
        result = sanitize("Observed behavior\n\nWorkaround: SECRET_SOLUTION\n\n[PR](https://example.test/pull/1)\nhttps://example.test/commit/SECRET")
        self.assertNotIn("SECRET", result["prose"])
        self.assertNotIn("https://", result["prose"])
        self.assertIn("Observed behavior", result["prose"])

    def test_missing_body_is_not_complete_contract(self):
        self.assertEqual(sanitize(None)["status"], "MISSING_BODY")
        self.assertFalse(sanitize(None)["complete_contract"])

    def test_pull_request_body_never_sanitized_or_exposed(self):
        class Response:
            status = 200
            url = "https://api.github.com/repos/Textualize/rich/issues/999"
            headers = {}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return b'{"pull_request": {}, "body": "SECRET_PATCH"}'
        with patch("recover.urllib.request.urlopen", return_value=Response()), patch("recover.sanitize") as sanitizer:
            result = recover_issue("synthetic", 999)
        sanitizer.assert_not_called()
        self.assertEqual(result["status"], "REJECTED_PULL_REQUEST_BODY_NOT_INSPECTED")
        self.assertNotIn("SECRET", str(result))

    def test_partial_metadata_does_not_attest_freshness(self):
        row = {"task_id": "synthetic", "repository": "synthetic_repo"}
        result = eligible_metadata(row, set(), set(), set(), {})
        self.assertFalse(result["eligible"])
        self.assertIn("opaque holdout attestation absent", result["blockers"])

    def test_consumed_task_cannot_be_overridden_by_true_attestations(self):
        row = {"task_id": "synthetic", "repository": "synthetic_repo", "fresh_for_validation": True, "holdout": False}
        result = eligible_metadata(row, {"synthetic"}, set(), set(), {
            "all_current_sources_reconciled": True, "reviewer": "synthetic", "opaque_holdout_exclusion": True})
        self.assertFalse(result["eligible"])
        self.assertIn("consumed task", result["blockers"])

    def test_design_and_exclusion_conflicts_remain_explicit(self):
        result = eligible_metadata({"task_id": "synthetic", "repository": "synthetic_repo"}, set(),
                                   {"synthetic"}, {"synthetic"}, {})
        self.assertIn("design-exposed task", result["blockers"])
        self.assertIn("excluded task", result["blockers"])

    def test_missing_repository_blocks_even_with_all_attestations(self):
        result = eligible_metadata({"task_id": "synthetic", "fresh_for_validation": True, "holdout": False}, set(), set(), set(),
                                   {"all_current_sources_reconciled": True, "reviewer": "synthetic", "opaque_holdout_exclusion": True})
        self.assertFalse(result["eligible"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
