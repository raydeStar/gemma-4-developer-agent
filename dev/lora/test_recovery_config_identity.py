"""Docker metadata omission regression; CPU fixtures only, never a daemon."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from recovery_prepared_runtime import PreparedContainerManager as Manager
import recovery_live_probe as probe
import recovery_live_probe_v2 as followup
import test_recovery_live_probe as probe_tests
from test_recovery_live_probe import ProbeContainer


class ConfigIdentityTests(unittest.TestCase):
    def setUp(self):
        self.config = {'Env': ['PATH=/bin', 'OMP_NUM_THREADS=1'],
                       'User': '', 'WorkingDir': probe.TOY_ROOT,
                       'Cmd': ['sleep', 'infinity'], 'Entrypoint': [], 'Volumes': {}}

    def checksum(self, config):
        return Manager.config_sha256({'Config': config})

    def test_omitted_null_and_empty_defaults_match_without_mutating_raw_metadata(self):
        expected = self.checksum(self.config)
        for key in ('User', 'Entrypoint', 'Volumes'):
            for missing in (False, True):
                with self.subTest(key=key, missing=missing):
                    current = copy.deepcopy(self.config)
                    if missing:
                        current.pop(key)
                    else:
                        current[key] = None
                    before = copy.deepcopy(current)
                    self.assertEqual(self.checksum(current), expected)
                    self.assertEqual(current, before)

    def test_real_config_changes_remain_distinct(self):
        changes = {'User': '1000', 'Entrypoint': ['/bin/sh'], 'Volumes': {'/data': {}},
                   'Env': list(reversed(self.config['Env'])), 'WorkingDir': '/other',
                   'Cmd': ['sleep', '60']}
        for key, value in changes.items():
            with self.subTest(key=key):
                self.assertNotEqual(self.checksum({**self.config, key: value}), self.checksum(self.config))

    def test_false_or_wrongly_typed_values_are_not_treated_as_empty(self):
        for key, values in {'User': [False, 0, []], 'Entrypoint': [False, '', [0]],
                            'Volumes': [False, [], {'/data': False}]}.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.checksum({**self.config, key: value})

    def test_saved_live_image_exposes_the_literal_comparison_problem(self):
        path = probe.BASE / 'live-cpu-probe-failure-20261013/derived-image-inspect.json'
        image = json.loads(path.read_bytes())[0]
        config = image['Config']
        self.assertTrue(all(key not in config for key in ('User', 'Entrypoint', 'Volumes')))
        expanded = {**config, 'User': '', 'Entrypoint': [], 'Volumes': {}}
        def old_hash(value):
            return probe.digest(json.dumps({key: value.get(key) for key in self.config},
                                           sort_keys=True, separators=(',', ':')).encode())
        self.assertNotEqual(old_hash(config), old_hash(expanded))
        self.assertEqual(self.checksum(config), self.checksum(expanded))

    def full_fixture(self):
        fixture = probe_tests.ProbeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        create = fixture.client.containers.create
        def create_container(*args, **kwargs):
            value = create(*args, **kwargs)
            value.attrs['Config'].setdefault('User', '')
            value.attrs['Config'].setdefault('Entrypoint', [])
            value.attrs['Config'].setdefault('Volumes', {})
            return value
        fixture.client.containers.create = create_container
        return fixture

    def test_full_lifecycle_with_docker_omitted_empty_image_fields(self):
        fixture = self.full_fixture()
        commit = ProbeContainer.commit
        def commit_image(container, **kwargs):
            image = commit(container, **kwargs)
            for key in ('User', 'Entrypoint', 'Volumes'):
                if image.attrs['Config'].get(key) in (None, '', [], {}):
                    image.attrs['Config'].pop(key, None)
            return image
        with patch.object(ProbeContainer, 'commit', commit_image):
            result = fixture.run_probe()
        self.assertEqual(result['state'], 'SYNTHETIC_DOCKER_RECOVERY_AND_VERIFICATION_PASSED', result)
        self.assertEqual(result['scripted_dispatches'], [2, 1, 3])
        self.assertEqual((result['f2p_passed'], result['p2p_passed']), (1, 1))
        self.assertEqual(len(fixture.client.created), 4)
        self.assertTrue(result['owned_containers_removed'])
        self.assertEqual(fixture.source.archive, fixture.original_archive)
        self.assertTrue((fixture.opaque/'initial/builder-config.json').exists())
        self.assertTrue((fixture.opaque/'initial/committed-image.json').exists())

    def test_commit_with_real_user_change_fails_and_retains_image_identity(self):
        fixture = self.full_fixture()
        commit = ProbeContainer.commit
        def commit_image(container, **kwargs):
            image = commit(container, **kwargs)
            image.attrs['Config']['User'] = '1000'
            return image
        with patch.object(ProbeContainer, 'commit', commit_image):
            result = fixture.run_probe()
        self.assertEqual(result['state'], 'SYNTHETIC_PROBE_FAILED_NO_RETRY')
        self.assertEqual(len(fixture.client.created), 1)
        self.assertTrue(result['owned_containers_removed'])
        prepared = json.loads((fixture.opaque/'initial/result.json').read_bytes())
        self.assertIn(prepared['created_image_id'], fixture.client.image_map)
        self.assertTrue((fixture.opaque/'initial/committed-image.json').exists())

    def test_followup_binds_its_own_source_and_separate_destinations(self):
        self.assertNotEqual(followup.PROPOSAL, probe.PROPOSAL)
        self.assertNotEqual(followup.DESTINATION, probe.DESTINATION)
        self.assertNotEqual(followup.OPAQUE, probe.OPAQUE)
        self.assertIn('recovery_live_probe_v2.py', followup.sources())
        fixture = self.full_fixture()
        with self.assertRaisesRegex(ValueError, 'source'):
            followup.execute(fixture.client, fixture.plan, fixture.destination, fixture.opaque,
                             observe=fixture.observe)
        self.assertEqual(fixture.client.created, [])


if __name__ == '__main__':
    unittest.main()
