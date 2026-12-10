"""CPU fixtures exercise data preservation and failure boundaries, not task answers."""
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import recovery_capsule as capsule


@unittest.skipUnless(os.name == 'posix', 'Use the task POSIX runtime')
class CapsuleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.ws = self.base/'workspace'
        self.ws.mkdir()
        (self.ws/'.git').mkdir()
        (self.ws/'.git/HEAD').write_bytes(b'ref: refs/heads/main\n')
        (self.ws/'.gitignore').write_bytes(b'ignored.bin\n')
        (self.ws/'ignored.bin').write_bytes(b'\x00ignored\xff')
        (self.ws/'scratch.py').write_bytes(b'print("untracked")\n')
        (self.ws/'run.sh').write_bytes(b'#!/bin/sh\nprintf fixture\n')
        (self.ws/'run.sh').chmod(0o755)
        os.symlink('scratch.py', self.ws/'alias.py')
        os.link(self.ws/'ignored.bin', self.ws/'linked.bin')
        self.out = self.base/'capsule'
        self.bodies = dict(request_body=b'{ "messages": [ ] }\n',
                           response_body=b'  raw transport bytes\n',
                           conversation_body=b'[" original spacing "]\n',
                           bindings={'task': 'synthetic-only', 'runtime': 'fixture'},
                           quiescence_receipt={'kind': 'single-threaded-CPU-fixture'})

    def take(self, **kwargs):
        return capsule.capture(self.ws, self.out, **self.bodies, **kwargs)

    def test_roundtrip_preserves_untracked_ignored_links_and_exact_bodies(self):
        receipt = self.take()
        (self.ws/'scratch.py').unlink()
        (self.ws/'later.txt').write_text('must not enter earlier capture')
        target = self.base/'restored'
        result = capsule.restore(self.out, target, expected_manifest_sha256=receipt['manifest_sha256'])
        self.assertEqual(result['request_body'], self.bodies['request_body'])
        self.assertEqual(result['response_body'], self.bodies['response_body'])
        self.assertEqual(result['conversation_body'], self.bodies['conversation_body'])
        self.assertEqual((target/'alias.py').read_bytes(), b'print("untracked")\n')
        self.assertEqual((target/'.git/HEAD').read_bytes(), b'ref: refs/heads/main\n')
        self.assertFalse((target/'later.txt').exists())
        self.assertEqual((target/'ignored.bin').stat().st_ino, (target/'linked.bin').stat().st_ino)
        self.assertEqual((target/'run.sh').stat().st_mode & 0o777, 0o755)
        self.assertFalse(json.loads((self.out/'manifest.json').read_text())['training_admission'])

    def test_archive_corruption_is_rejected_before_destination_creation(self):
        receipt = self.take()
        with (self.out/'workspace.tar').open('r+b') as stream:
            stream.seek(1500)
            stream.write(b'changed')
        target = self.base/'restore'
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            capsule.restore(self.out, target, expected_manifest_sha256=receipt['manifest_sha256'])
        self.assertFalse(target.exists())

    def test_changed_manifest_is_rejected_even_with_recomputed_local_file_hashes(self):
        receipt = self.take()
        manifest = json.loads((self.out/'manifest.json').read_text())
        manifest['source_workspace'] = 'forged'
        (self.out/'manifest.json').write_bytes(capsule.encode(manifest))
        with self.assertRaisesRegex(ValueError, 'manifest digest mismatch'):
            capsule.restore(self.out, self.base/'restore', expected_manifest_sha256=receipt['manifest_sha256'])

    def test_external_link_does_not_read_or_copy_external_contents(self):
        os.symlink('../secret', self.ws/'escape')
        (self.base/'secret').write_text('outside')
        with self.assertRaisesRegex(ValueError, 'escapes'):
            self.take()
        self.assertFalse((self.out/'manifest.json').exists())
        self.assertFalse((self.out/'workspace.tar').exists())
        self.assertTrue((self.out/'failure.json').exists())

    def test_live_change_rejects_capture_and_preserves_failed_attempt(self):
        original = capsule._write_archive
        def changing_writer(workspace, archive, rows):
            original(workspace, archive, rows)
            (workspace/'scratch.py').write_bytes(b'changed after archive\n')
        with patch.object(capsule, '_write_archive', changing_writer):
            with self.assertRaisesRegex(ValueError, 'changed during capture'):
                self.take()
        self.assertFalse((self.out/'manifest.json').exists())
        self.assertTrue((self.out/'workspace.tar').exists())
        with self.assertRaises(FileExistsError):
            self.take()

    def test_size_cap_stops_before_archive_or_valid_manifest(self):
        with self.assertRaisesRegex(ValueError, 'byte cap'):
            self.take(max_bytes=8)
        self.assertFalse((self.out/'workspace.tar').exists())
        self.assertFalse((self.out/'manifest.json').exists())

    def test_restore_refuses_existing_destination_without_mutation(self):
        receipt = self.take()
        target = self.base/'restore'
        target.mkdir()
        (target/'keep').write_bytes(b'untouched')
        with self.assertRaises(FileExistsError):
            capsule.restore(self.out, target, expected_manifest_sha256=receipt['manifest_sha256'])
        self.assertEqual((target/'keep').read_bytes(), b'untouched')

    def test_unsupported_fifo_rejected_without_reading_it(self):
        os.mkfifo(self.ws/'pipe')
        with self.assertRaisesRegex(ValueError, 'FIFO'):
            self.take()
        self.assertFalse((self.out/'manifest.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
