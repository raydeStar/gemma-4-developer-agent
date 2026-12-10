"""Synthetic CPU checks for build receipts; no Docker, datasets, or model services."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
import run_local
import runtime_identity


class FakeDistribution:
    version = '1.2.3'
    metadata = {'Name': 'demo-wheel'}
    files = []

    def __init__(self, wheel, installed_hash):
        self.wheel, self.installed_hash = wheel, installed_hash

    def read_text(self, name):
        return json.dumps({'url':self.wheel.as_uri(), 'archive_info':{'hashes':{'sha256':self.installed_hash}}})


class IdentityTests(unittest.TestCase):
    def test_same_version_changed_wheel_is_visible(self):
        with tempfile.TemporaryDirectory() as directory:
            wheel = Path(directory)/'demo-1.2.3.whl'
            wheel.write_bytes(b'original')
            expected = hashlib.sha256(b'original').hexdigest()
            dist = FakeDistribution(wheel, expected)
            # POSIX URL path on Windows is tested with a mock local filesystem conversion.
            with patch.object(runtime_identity.md,'distributions',return_value=[dist]), \
                 patch.object(runtime_identity.md,'distribution',return_value=dist), \
                 patch.object(runtime_identity,'installation_receipts',return_value={}), \
                 patch.object(runtime_identity,'Path',return_value=wheel):
                receipt = runtime_identity.capture()
                self.assertTrue(receipt['wheel_hashes']['demo-wheel']['archive_matches_install_record'])
                wheel.write_bytes(b'changed bytes, same version')
                receipt = runtime_identity.capture()
                self.assertFalse(receipt['wheel_hashes']['demo-wheel']['archive_matches_install_record'])
                self.assertEqual(receipt['wheel_hashes']['demo-wheel']['installed_archive_sha256'],expected)
                self.assertEqual(receipt['packages']['demo-wheel'],'1.2.3')

    def test_collects_every_distinct_host_and_fails_closed(self):
        groups={name:{'python':host} for name,host in [('a','/env/a'),('b','/env/a'),('c','/env/c')]}
        with patch.object(run_local.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'{"packages":{}}')) as run:
            receipts=run_local.capture_runtime_identities(groups)
            self.assertEqual(set(receipts),{'/env/a','/env/c'})
            self.assertEqual(run.call_count,2)
        with patch.object(run_local.subprocess,'run',side_effect=subprocess.CalledProcessError(1,[])):
            with self.assertRaises(subprocess.CalledProcessError):
                run_local.capture_runtime_identities(groups)

    def test_live_harness_preserves_heldout_interpreter(self):
        routes={'demo_1':{'python':'/frozen/v1/bin/python'}}
        groups=run_local.task_routes(['demo_1','rich_synthetic'],'0213live',heldout_routes=routes)
        self.assertEqual(groups['heldout-demo']['python'],'/frozen/v1/bin/python')
        self.assertEqual(groups['standard']['python'],run_local.WSL_PYTHON['0213live'])


if __name__ == '__main__':
    unittest.main()
