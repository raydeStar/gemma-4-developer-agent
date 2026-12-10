#!/usr/bin/env python3
"""Synthetic-only tests for extractor logic; no benchmark artifacts are opened."""

from __future__ import annotations

import unittest

from extractor import (
    classify_search_transition,
    event_kind,
    infer_agent_base_presence,
    inspection_facets,
    issue_and_tree,
    parse_observation,
    provenance_for_terms,
)


class ExtractorSyntheticTests(unittest.TestCase):
    def test_issue_and_pre_action_tree_are_separate(self) -> None:
        prompt = (
            "Problem Statement:\nFix widget width\n\n## Task Budget\n- bounded\n"
            "## Workspace Layout\n```\n.\n./src\n./src/widget.py\n```\n"
        )
        issue, tree, paths = issue_and_tree(prompt)
        self.assertEqual(issue, "Fix widget width")
        self.assertIn("./src/widget.py", tree)
        self.assertIn("src/widget.py", paths)

    def test_observation_json_is_parsed_without_execution(self) -> None:
        step = {"observation": {"content": '{"status":"ok","stdout":"src/widget.py\\n"}'}}
        self.assertEqual(parse_observation(step)["stdout"], "src/widget.py\n")

    def test_tool_classification(self) -> None:
        self.assertEqual(event_kind("read_file", {"filepath": "src/widget.py"}), "targeted_read")
        self.assertEqual(event_kind("run_command", {"command": 'rg "Widget" src'}), "search")
        self.assertEqual(event_kind("run_command", {"command": "pytest tests/test_widget.py"}), "test_execution")

    def test_prior_repository_evidence_precedes_grounded_refinement(self) -> None:
        known = {"normalize_width": [("R", "run:step:2:call:0")]}
        provenance = provenance_for_terms(["normalize_width"], known)
        transition = classify_search_transition(
            "search", 'rg "normalize_width" src', provenance, ['rg "width" src'], "zero_result"
        )
        self.assertEqual(provenance[0]["primary_provenance"], "R")
        self.assertEqual(transition, "evidence_source_pivot")

    def test_unseen_term_is_hypothesis_not_hallucination(self) -> None:
        provenance = provenance_for_terms(["magic_width"], {})
        self.assertEqual(provenance[0]["primary_provenance"], "H")
        self.assertEqual(provenance[0]["source_event_refs"], [])

    def test_grounded_path_does_not_sanitize_an_invented_symbol(self) -> None:
        provenance = [
            {"provenance_codes": ["T"], "primary_provenance": "T"},
            {"provenance_codes": ["H"], "primary_provenance": "H"},
        ]
        transition = classify_search_transition(
            "search", 'rg "invented_symbol" src', provenance, ['rg "known" src'], "zero_result"
        )
        self.assertEqual(transition, "mixed_grounded_and_unsupported")

    def test_exact_repetition_is_not_reformulation(self) -> None:
        provenance = [{"provenance_codes": ["I"], "primary_provenance": "I"}]
        transition = classify_search_transition(
            "search", 'rg "width" src', provenance, ['rg "width" src'], "zero_result"
        )
        self.assertEqual(transition, "repeated_query")

    def test_pre_edit_read_confirms_base_existence_but_first_write_does_not(self) -> None:
        events = [
            {"event_kind": "targeted_read", "target_path": "src/widget.py", "visible_paths": []},
            {"event_kind": "write", "target_path": "repro.py", "visible_paths": []},
        ]
        presence = infer_agent_base_presence(["src/widget.py", "repro.py"], set(), events)
        self.assertEqual(presence["src/widget.py"], "EXISTING_CONFIRMED_BY_PRE_EDIT_READ")
        self.assertEqual(presence["repro.py"], "UNKNOWN_FIRST_OPERATION_WRITE")

    def test_inspection_facets_are_observable_only(self) -> None:
        facets = inspection_facets(
            "search",
            'grep -r "get_dependant" tests pyproject.toml',
            "from fastapi.dependencies import get_dependant",
        )
        self.assertEqual(
            facets,
            [
                "test_inspection",
                "configuration_inspection",
                "import_trace",
                "caller_or_dependency_trace",
            ],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
