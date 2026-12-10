"""Synthetic checks for the metadata-only portability boundary."""
import json
from pathlib import Path
import tempfile
import unittest

from stage_onpolicy_metadata import metadata_files, sha, stage


class MetadataStagingTests(unittest.TestCase):
    def fixture(self, directory):
        root = Path(directory)
        parent = root / 'envs/toy'
        task = parent.parent / 'toy_1'
        site = task / 'lib/python3.12/site-packages'
        meta = site / 'toy-1.dist-info/METADATA'
        meta.parent.mkdir(parents=True)
        meta.write_bytes(b'Name: toy\nVersion: 1\n')
        (site / 'do_not_copy.py').write_text('raise RuntimeError("not metadata")')
        receipt = {'instance_id': 'toy_1', 'parent': str(parent), 'snapshot_sha256': 'synthetic',
                   'copied_metadata_files': ['toy-1.dist-info/METADATA']}
        receipt_path = task / 'metadata-ready.json'
        receipt_path.write_text(json.dumps(receipt))
        row = {'instance_id': 'toy_1', 'snapshot_sha256': 'synthetic',
               'metadata_receipt_sha256': sha(receipt_path), 'environment_recipe': 'source/toy'}
        return row, {'local_parent': str(parent)}, receipt, receipt_path, site

    def test_exact_metadata_only_and_existing_output_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            row, recipe, _, _, _ = self.fixture(directory)
            root = Path(directory)
            source = root / 'source.json'
            source.write_text(json.dumps({'roster': [row], 'environment_recipes': {'source/toy': recipe}}))
            target = root / 'portable'; target.mkdir()
            (target / 'manifest.json').write_text(json.dumps({'source_manifest_sha256': sha(source), 'roster': [row]}))
            result = stage(source, target)
            self.assertEqual((result['tasks'], result['files'], result['model_calls']), (1, 1, 0))
            self.assertFalse(list((target / 'base-metadata').rglob('*.py')))
            self.assertEqual((target / 'base-metadata/toy_1/toy-1.dist-info/METADATA').read_bytes(), b'Name: toy\nVersion: 1\n')
            with self.assertRaises(FileExistsError):
                stage(source, target)

    def test_changed_receipt_and_code_or_escape_inventory_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            row, recipe, receipt, receipt_path, _ = self.fixture(directory)
            receipt_path.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'receipt changed'):
                metadata_files(row, recipe)
            for name in ('do_not_copy.py', '../outside/METADATA', '/outside.dist-info/METADATA', 'x.dist-info/../../code.py'):
                receipt['copied_metadata_files'] = [name]
                receipt_path.write_text(json.dumps(receipt))
                row['metadata_receipt_sha256'] = sha(receipt_path)
                with self.subTest(name=name), self.assertRaises(ValueError):
                    metadata_files(row, recipe)

    def test_symlink_outside_environment_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            row, recipe, _, _, site = self.fixture(directory)
            path = site / 'toy-1.dist-info/METADATA'
            path.unlink()
            outside = Path(directory) / 'outside'; outside.write_text('outside')
            try:
                path.symlink_to(outside)
            except OSError:
                self.skipTest('Symlinks unavailable on this host')
            with self.assertRaisesRegex(ValueError, 'escapes'):
                metadata_files(row, recipe)


if __name__ == '__main__':
    unittest.main()
