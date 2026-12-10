"""CPU-only checks for evidence preservation across paginated flat downloads."""
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from recover_colab_evidence import download_one, list_all, safe_path


class EvidenceRecoveryTests(unittest.TestCase):
    def test_pagination_keeps_every_file(self):
        def page(source, page_token=None, page_size=None):
            self.assertEqual(source, 'owner/dataset/7')
            name, token = ('groups/a/summary.json', 'next') if page_token is None else ('groups/b/summary.json', '')
            return SimpleNamespace(error_message='', next_page_token=token,
                                   files=[SimpleNamespace(name=name, total_bytes=3)])
        rows = list_all(SimpleNamespace(dataset_list_files=page), 'owner/dataset/7')
        self.assertEqual([r['name'] for r in rows], ['groups/a/summary.json', 'groups/b/summary.json'])

    def test_bad_paths_and_repeated_pages_fail_closed(self):
        for name in ('../secret', '/absolute', 'C:/absolute', 'a\\b', 'a//b'):
            with self.assertRaises(ValueError):
                safe_path(name)
        page = SimpleNamespace(error_message='', next_page_token='again', files=[])
        with self.assertRaisesRegex(ValueError, 'pagination repeated'):
            list_all(SimpleNamespace(dataset_list_files=lambda *a, **k: page), 'owner/dataset/7')

    def test_basename_downloads_preserve_distinct_worker_summaries(self):
        def download(source, name, path, quiet):
            (Path(path) / Path(name).name).write_text('one' if '/a/' in name else 'two')
        api = SimpleNamespace(dataset_download_file=download)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ('groups/a/summary.json', 'groups/b/summary.json'):
                download_one(api, 'owner/dataset/7', {'name': name, 'size': 3}, root)
            self.assertEqual((root / 'groups/a/summary.json').read_text(), 'one')
            self.assertEqual((root / 'groups/b/summary.json').read_text(), 'two')
            with self.assertRaises(FileExistsError):
                download_one(api, 'owner/dataset/7', {'name': 'groups/a/summary.json', 'size': 3}, root)


if __name__ == '__main__':
    unittest.main()
