"""Real temporary Git/filesystem setup behind a fake image API; no live Docker."""
import copy
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import unittest
from unittest.mock import patch

from recovery_container_capsule import encode
from recovery_initial_image import INVENTORY, create_options, prepare_image
from recovery_prepared_runtime import PreparedContainerManager, digest
import test_recovery_container_capsule as capsule_fixture
import test_recovery_correction as correction_fixture


TEMPLATE = ("git clean -fd -e '*.egg-info' -e '.tox' -e '.venv' && git checkout BOUND_BASE_COMMIT -f "
    "&& git reset --hard HEAD && git checkout -b scaleswe && git config user.email 'scaleswe@example.com' "
    "&& git config user.name 'scaleswe-engine' && rm -f .git/packed-refs "
    "&& find .git/refs/heads -type f ! -name 'scaleswe' -delete && rm -rf .git/refs/tags .git/refs/remotes "
    "&& git reflog expire --expire=now --all && git gc --prune=now --aggressive\\n")


class BuilderContainer(correction_fixture.MappedContainer):
    def exec_run(self, command, **kwargs):
        mapped = list(command)
        outer = shlex.split(command[-1])
        inner = shlex.split(outer[-1])
        if len(inner) >= 3 and inner[-3] == INVENTORY:
            self.assert_inventory_args(inner)
            inner[0] = sys.executable
            inner[-2] = str(self.fullroot)
            outer[-1] = shlex.join(inner)
            mapped[-1] = shlex.join(outer)
        result = super().exec_run(mapped, **kwargs)
        if 'git rev-parse --show-toplevel' in command[-1] and result.exit_code == 0:
            result.output = (result.output[0].replace(str(self.root).encode(),
                self.attrs['Config']['WorkingDir'].encode()), result.output[1])
        return result

    @staticmethod
    def assert_inventory_args(args):
        assert args[-2] == '/' and args[-3] == INVENTORY

    def put_archive(self, *args, **kwargs):
        raise AssertionError('Preparation must not upload any input files')

    def commit(self, **kwargs):
        image = super().commit(**kwargs)
        image.attrs['Size'] = len(image.archive)
        return image


class InitialImageTests(unittest.TestCase):
    def setUp(self):
        capsule_fixture.CapsuleTests.setUp(self)
        self.source_branch = capsule_fixture.git(self.root, 'branch', '--show-current').decode().strip()
        source = self.client.image_map[self.container.attrs['Image']]
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w') as archive:
            archive.add(self.fullroot, arcname='rootfs')
        source.archive = buffer.getvalue()
        source.attrs['Size'] = len(source.archive)
        manifest = {'schemaVersion': 2, 'config': {'digest': source.id}, 'layers': []}
        self.manifest = encode(manifest)
        reference = 'fixture/scaleswe@sha256:'+digest(self.manifest)
        source.attrs['RepoDigests'] = [reference]
        self.client.image_map[reference] = source
        self.metadata = {'config_sha256': source.id.removeprefix('sha256:'), 'os': 'linux',
            'architecture': 'amd64', 'working_dir': str(self.root),
            'rootfs_diff_ids': source.attrs['RootFS']['Layers']}
        self.plan = {'state': 'INITIAL_IMAGE_PREPARATION_BOUND_NOT_EXECUTED',
            'task_id': 'synthetic_prepared', 'root': str(self.root), 'base_commit': self.commit,
            'owner': 'initial-builder-fixture', 'source_image': reference,
            'setup_template_sha256': digest(TEMPLATE.encode()),
            'source_setup_sha256': digest(TEMPLATE.replace('BOUND_BASE_COMMIT', self.commit).encode()),
            'maximum_image_bytes': 16*1024*1024, 'initial_controls_passed': True,
            'control_receipt_sha256': 'synthetic-control-receipt'}
        self.original_create = self.client.containers.create
        self.client.containers.create = self.create
        self.client.containers.list = lambda **kwargs: [
            container for container in self.client.created if not container.removed
            and container.attrs['Config']['Labels']['gemma.recovery.owner'] == self.plan['owner']]

    def create(self, *args, **kwargs):
        value = self.original_create(*args, **kwargs)
        value.__class__ = BuilderContainer
        value.attrs['Image'] = self.client.images.get(args[0]).id
        env = dict(item.split('=', 1) for item in value.attrs['Config']['Env'])
        env.update(kwargs['environment'])
        value.attrs['Config']['Env'] = [key+'='+item for key, item in env.items()]
        value.attrs['State']['Status'] = 'created'
        return value

    def prepare(self):
        return prepare_image(self.client, self.plan, self.directory/'public', self.directory/'opaque',
            reviewed_template=TEMPLATE, manifest_bytes=self.manifest, config_metadata=self.metadata,
            minimum_free_bytes=0)

    def test_prepares_fresh_base_without_evaluator_upload_and_can_start_manager(self):
        result = self.prepare()
        self.assertEqual(result['state'], 'INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED')
        self.assertEqual(result['cleanup_state'], 'OWNED_BUILDER_REMOVED')
        self.assertEqual(result['files_uploaded'], 0)
        self.assertEqual(result['evaluator_inputs_opened'], 0)
        self.assertEqual(result['tests_run'], 0)
        inventory = json.loads((self.directory/'opaque/filesystem-inventory.json').read_bytes())
        dependency = next(row for row in inventory['files'] if row['path'] == '/usr/local/lib/package/module.py')
        self.assertEqual(dependency['sha256'], digest(b'dependency = 1\n'))
        image = self.client.images.get(result['prepared_image_id'])
        prepared_container = self.client.containers.create(image.id, **create_options(self.plan, 'episode-fixture'))
        prepared_container.start()
        manager = capsule_fixture.FixtureManager(prepared_container, owner='episode-fixture',
            task_id=self.plan['task_id'], image_id=image.id, root=self.plan['root'], base_commit=self.commit,
            expected_config_sha256=result['prepared_config_sha256'])
        manager.start()
        self.assertEqual(manager.attestation['state'], 'PREPARED_RUNTIME_BOUND')
        manager.stop(prepared_container.id)
        self.assertEqual(capsule_fixture.git(self.root, 'branch', '--show-current').decode().strip(), self.source_branch)

    def test_setup_template_drift_rejected_before_container_creation(self):
        self.plan['source_setup_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'Source setup'):
            self.prepare()
        self.assertFalse(self.client.created)

    def test_missing_initial_controls_rejected_before_creation(self):
        self.plan['initial_controls_passed'] = False
        with self.assertRaisesRegex(ValueError, 'Passing initial controls'):
            self.prepare()
        self.assertFalse(self.client.created)

    def test_source_image_drift_rejected_before_creation(self):
        self.client.images.get(self.plan['source_image']).attrs['RootFS']['Layers'] = ['wrong']
        result = self.prepare()
        self.assertEqual(result['state'], 'INITIAL_IMAGE_PREPARATION_FAILED_NO_RETRY')
        self.assertFalse(self.client.created)

    def test_extra_mount_rejected_and_only_owned_builder_removed(self):
        def mounted(*args, **kwargs):
            container = self.create(*args, **kwargs)
            container.attrs['Mounts'] = [{'Destination': '/outside'}]
            return container
        self.client.containers.create = mounted
        result = self.prepare()
        self.assertEqual(result['state'], 'INITIAL_IMAGE_PREPARATION_FAILED_NO_RETRY')
        self.assertTrue(self.client.created[0].removed)
        self.assertFalse(self.container.removed)
        self.assertFalse(self.client.created[0].commands)

    def test_dirty_source_layer_rejected_before_setup(self):
        def dirty(*args, **kwargs):
            container = self.create(*args, **kwargs)
            container.changes = [{'Path': '/changed', 'Kind': 1}]
            return container
        self.client.containers.create = dirty
        result = self.prepare()
        self.assertEqual(result['state'], 'INITIAL_IMAGE_PREPARATION_FAILED_NO_RETRY')
        self.assertFalse(self.client.created[0].commands)
        self.assertTrue(self.client.created[0].removed)

    def test_unknown_setup_exit_stops_without_commit_or_retry(self):
        def unknown(*args, **kwargs):
            container = self.create(*args, **kwargs)
            container.unknown_command = 'git clean'
            return container
        self.client.containers.create = unknown
        result = self.prepare()
        container = self.client.created[0]
        self.assertEqual(result['state'], 'INITIAL_IMAGE_PREPARATION_FAILED_NO_RETRY')
        self.assertEqual(container.commits, 0)
        self.assertEqual(sum('git clean' in row[0][-1] for row in container.commands), 1)
        self.assertTrue(container.removed)
        journal = json.loads((self.directory/'opaque/journal.json').read_bytes())
        self.assertTrue(any(row.get('state') == 'EXECUTION_OUTCOME_UNKNOWN' for row in journal))

    def test_preparation_artifacts_cannot_be_overwritten(self):
        self.prepare()
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertEqual(len(self.client.created), 1)

    def test_journal_failure_still_removes_builder_and_blocks_readiness(self):
        with patch('recovery_initial_image.preserve_journal', side_effect=OSError('Synthetic disk failure')):
            result = self.prepare()
        self.assertEqual(result['state'], 'PREPARATION_EVIDENCE_FAILED_NO_RETRY')
        self.assertTrue(self.client.created[0].removed)

    def test_unknown_cleanup_does_not_return_a_ready_image(self):
        attempts = []
        def fails_remove(*args, **kwargs):
            container = self.create(*args, **kwargs)
            def remove(**options):
                attempts.append(options)
                raise OSError('Synthetic unknown removal')
            container.remove = remove
            return container
        self.client.containers.create = fails_remove
        result = self.prepare()
        self.assertEqual(result['state'], 'PREPARATION_CLEANUP_UNCONFIRMED')
        self.assertEqual(len(attempts), 1)

    def test_full_inventory_rejects_special_file_and_has_bounded_bytes(self):
        root = self.directory/'inventory-only'
        root.mkdir()
        (root/'payload.bin').write_bytes(b'x'*1024)
        result = subprocess.run([sys.executable, '-B', '-I', '-S', '-c', INVENTORY, str(root), '16'],
                                capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'byte bound', result.stderr)
        (root/'payload.bin').unlink()
        import os
        os.mkfifo(root/'unsupported-pipe')
        result = subprocess.run([sys.executable, '-B', '-I', '-S', '-c', INVENTORY, str(root), '1024'],
                                capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'special file', result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
