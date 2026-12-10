import copy
import hashlib
import json
import unittest

from collection_image_identity import verify_image_identity


class ImageIdentityTests(unittest.TestCase):
    def setUp(self):
        self.config_digest = 'sha256:' + 'a' * 64
        self.body = json.dumps({'schemaVersion': 2, 'config': {'digest': self.config_digest}}).encode()
        self.digest = 'sha256:' + hashlib.sha256(self.body).hexdigest()
        self.reference = 'example/project@' + self.digest
        self.metadata = {'config_sha256': 'a' * 64, 'os': 'linux', 'architecture': 'amd64',
                         'working_dir': '/workspace/project', 'rootfs_diff_ids': ['sha256:' + 'b' * 64]}
        self.attrs = {'Id': self.digest, 'RepoDigests': [self.reference],
                      'Descriptor': {'digest': self.digest}, 'Os': 'linux', 'Architecture': 'amd64',
                      'Config': {'WorkingDir': '/workspace/project'},
                      'RootFS': {'Type': 'layers', 'Layers': self.metadata['rootfs_diff_ids']}, 'Size': 512}

    def check(self, attrs=None, body=None, metadata=None):
        return verify_image_identity(self.attrs if attrs is None else attrs,
                                     image_reference=self.reference,
                                     manifest_bytes=self.body if body is None else body,
                                     config_metadata=self.metadata if metadata is None else metadata,
                                     expected_workdir='/workspace/project', maximum_reported_bytes=1024)

    def test_containerd_manifest_and_classic_config_ids(self):
        self.assertEqual(self.check()['image_id_kind'], 'manifest')
        attrs = copy.deepcopy(self.attrs)
        attrs['Id'] = self.config_digest
        attrs.pop('Descriptor')
        self.assertEqual(self.check(attrs)['image_id_kind'], 'configuration')

    def test_digest_and_config_substitutions_are_rejected(self):
        with self.assertRaises(ValueError):
            self.check(body=self.body + b'\n')
        changed = {**self.metadata, 'config_sha256': 'c' * 64}
        with self.assertRaises(ValueError):
            self.check(metadata=changed)
        for update in ({'Id': 'sha256:' + 'c' * 64}, {'RepoDigests': []},
                       {'Descriptor': {'digest': self.config_digest}}, {'Descriptor': None}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.check({**self.attrs, **update})

    def test_platform_filesystem_mount_and_workdir_changes_are_rejected(self):
        updates = [{'Os': 'windows'}, {'Architecture': 'arm64'},
                   {'RootFS': {'Type': 'layers', 'Layers': ['sha256:' + 'c' * 64]}},
                   {'Config': {'WorkingDir': '/wrong'}},
                   {'Config': {'WorkingDir': '/workspace/project', 'Volumes': {'/data': {}}}},
                   {'Size': 1025}, {'Size': True}, {'Size': None}]
        for update in updates:
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.check({**self.attrs, **update})


if __name__ == '__main__':
    unittest.main(verbosity=2)
