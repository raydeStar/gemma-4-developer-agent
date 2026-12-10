"""Synthetic checks for additive source revisions and repository alias quarantine."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import catalog


class CatalogTests(unittest.TestCase):
    def test_expansion_preserves_original_reason_and_aliases_fail_closed(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            source = root / 'source'
            extra = source / 'expansion-fixture'
            extra.mkdir(parents=True)
            original = [dict(instance_id='new_1', repo='owner/new', base_commit='a',
                             prefilter_reasons=['repository_not_in_initial_light_dependency_roster']),
                        dict(instance_id='renamed_1', repo='new-owner/renamed', base_commit='b',
                             prefilter_reasons=[], status='kept', reason='validated')]
            (source / 'metadata.json').write_text(json.dumps(original))
            (extra / 'metadata.json').write_text(json.dumps([
                dict(instance_id='new_1', repo='owner/new', base_commit='a', prefilter_reasons=[])]))
            (source / 'repository-alias-exclusions-20261012.json').write_text(json.dumps(
                {'repositories': ['new-owner/renamed', 'old-owner/renamed']}))
            with patch.object(catalog, 'HERE', root):
                rows = {r['instance_id']: r for r in catalog.metadata()}
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows['new_1']['original_prefilter_reasons'], original[0]['prefilter_reasons'])
            self.assertEqual(rows['renamed_1']['status'], 'dropped')
            self.assertIn('repository_alias_present_in_training_inventory', rows['renamed_1']['prefilter_reasons'])

    def test_revision_cannot_replace_an_already_admitted_repository(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            source = root / 'source'
            extra = source / 'expansion-fixture'
            extra.mkdir(parents=True)
            row = dict(instance_id='old_1', repo='owner/old', base_commit='a', prefilter_reasons=[])
            for directory in (source, extra):
                (directory / 'metadata.json').write_text(json.dumps([row]))
            with patch.object(catalog, 'HERE', root), self.assertRaises(AssertionError):
                catalog.metadata()


if __name__ == '__main__': unittest.main()
