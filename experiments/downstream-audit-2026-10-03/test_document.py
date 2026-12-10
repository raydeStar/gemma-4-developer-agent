"""Synthetic checks for the distinct successful/attempted edit display markers."""
import unittest

from document import source_edit_markers


class DocumentMarkerContracts(unittest.TestCase):
    def test_successful_source_read_is_not_a_source_edit(self):
        timeline = [{"stage": "edit", "source_path_argument": True, "status": "ok", "step_id": 2},
                    {"stage": "inspection", "source_path_argument": True, "status": "ok", "step_id": 3}]
        self.assertEqual(source_edit_markers(timeline), {"last_attempt": 2, "last_success": 2})
        self.assertEqual(source_edit_markers(timeline[1:]), {"last_attempt": None, "last_success": None})

    def test_failed_late_edit_retains_distinct_success_marker(self):
        timeline = [{"stage": "edit", "source_path_argument": True, "status": "ok", "step_id": 2},
                    {"stage": "edit", "source_path_argument": True, "status": "error", "step_id": 4}]
        self.assertEqual(source_edit_markers(timeline), {"last_attempt": 4, "last_success": 2})


if __name__ == "__main__":
    unittest.main(verbosity=2)
