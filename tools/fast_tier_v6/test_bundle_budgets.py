"""Tier 0: real retained EvalConfig plus synthetic bundle bytes; no model or tasks."""
import ast
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import yaml

from bundle_config import (BundleConfigError, FIELDS, assert_bundle_budget_contract, effective_budget_values, engine_probe_metadata,
                           episode_config_kwargs, load_bundle_budgets, materialize_candidate)
from common import HERE, ROOT, linux_path, read


class BundleBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Load only configuration/limit modules from the actual pinned local wheels."""
        contract_value = read(HERE / 'config.json')['contract_root']
        contract = Path(linux_path(contract_value) if os.name != 'nt' else contract_value)
        cls.core_wheel = contract / 'pinned/wheels/swegemma-0.2.7-py3-none-any.whl'
        limits_wheel = contract / 'pinned/runtime-assets/adk_submission-0.2.12-py3-none-any.whl'
        cls.original_modules = dict(sys.modules)
        cls.source_hashes = {}

        def package(name):
            module = types.ModuleType(name)
            module.__path__ = []
            sys.modules[name] = module
            return module

        def module_from_member(wheel, name):
            member = name.replace('.', '/') + '.py'
            with zipfile.ZipFile(wheel) as archive:
                source = archive.read(member)
            cls.source_hashes[member] = hashlib.sha256(source).hexdigest()
            module = types.ModuleType(name)
            module.__file__ = str(wheel) + '!' + member
            module.__package__ = name.rsplit('.', 1)[0]
            sys.modules[name] = module
            exec(compile(source, module.__file__, 'exec'), module.__dict__)
            return module

        adk = package('adk_submission')
        module_from_member(limits_wheel, 'adk_submission.errors')
        limits = module_from_member(limits_wheel, 'adk_submission.limits')
        for name in ('GenerationConstraints', 'NumericRange', 'SubmissionLimits'):
            setattr(adk, name, getattr(limits, name))
        # Annotation-only compiler types and irrelevant app/cache configuration.
        # No ADK dispatch, serving library, client, sandbox or evaluator is imported.
        adk.AdapterManifest = object
        adk.ModelRegistry = object
        core_budget_wheel = ROOT / 'official/wheelhouse/adk_eval_core-0.1.0-py3-none-any.whl'
        package('adk_eval_core')
        package('adk_eval_core.budget')
        module_from_member(core_budget_wheel, 'adk_eval_core.errors')
        core_budget = module_from_member(core_budget_wheel, 'adk_eval_core.budget.budget')
        for name in ('ModelPricing', 'PricingTable', 'TokenBudget'):
            setattr(sys.modules['adk_eval_core.budget'], name, getattr(core_budget, name))
        for name, exported in [('google.adk.apps._configs', 'EventsCompactionConfig'),
                               ('google.adk.agents.context_cache_config', 'ContextCacheConfig')]:
            module = types.ModuleType(name)
            setattr(module, exported, types.SimpleNamespace)
            sys.modules[name] = module
        package('swegemma')
        module_from_member(cls.core_wheel, 'swegemma.budget')
        cls.actual_config = module_from_member(cls.core_wheel, 'swegemma.config').EvalConfig
        tree = ast.parse((HERE / 'worker.py').read_text(encoding='utf-8'))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'configuration')
        namespace = {'Path': Path, 'DATA': Path('SYNTHETIC_DATA'), 'episode_config_kwargs': episode_config_kwargs,
                     'assert_bundle_budget_contract': assert_bundle_budget_contract}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(HERE / 'worker.py'), 'exec'), namespace)
        cls.configuration = staticmethod(namespace['configuration'])

    @classmethod
    def tearDownClass(cls):
        prefixes = ('adk_submission', 'adk_eval_core', 'swegemma', 'google.adk')
        for name in list(sys.modules):
            if name.startswith(prefixes) and name not in cls.original_modules:
                del sys.modules[name]
        for name, module in cls.original_modules.items():
            if name.startswith(prefixes):
                sys.modules[name] = module

    def write_bundle(self, folder, values):
        folder.mkdir()
        (folder / 'agent.yaml').write_text('agent_class: LlmAgent\nname: synthetic\n')
        (folder / 'eval_config.yaml').write_text(yaml.safe_dump({'evaluation': values}))
        return folder

    def assert_actual_config(self, bundle, values, role='BASELINE'):
        result = self.configuration(bundle, Path('SYNTHETIC_OUTPUT'), {'image_id': 'MOCK'}, episode_role=role)
        self.assertIs(type(result), self.actual_config)
        self.assertEqual(effective_budget_values(result), values)
        self.assertEqual({name: getattr(result, name) for name in FIELDS}, values)
        return result

    def test_exact_b00_members_and_actual_episode_budgets(self):
        self.assertEqual(hashlib.sha256((HERE / 'B00/agent.yaml').read_bytes()).hexdigest(),
                         '2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765')
        self.assertEqual(hashlib.sha256((HERE / 'B00/eval_config.yaml').read_bytes()).hexdigest(),
                         '65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c')
        self.assert_actual_config(HERE / 'B00', {'timeout_seconds': 60, 'max_tool_calls': 60,
                                               'max_time_minutes': 4, 'max_turns': 40})

    def test_nondefault_directory_budgets_reach_real_episode_config(self):
        values = dict(zip(FIELDS, [7, 3, 0.125, 9]))
        with tempfile.TemporaryDirectory() as directory:
            bundle = self.write_bundle(Path(directory) / 'candidate', values)
            self.assert_actual_config(bundle, values)

    def test_mismatched_construction_override_is_rejected_for_each_limit(self):
        values = dict(zip(FIELDS, [7, 3, 0.125, 9]))
        with tempfile.TemporaryDirectory() as directory:
            bundle = self.write_bundle(Path(directory) / 'candidate', values)
            for name in FIELDS:
                kwargs = episode_config_kwargs(bundle)
                kwargs[name] = values[name] + 1
                with self.subTest(field=name), patch.dict(
                        self.configuration.__globals__,
                        {'episode_config_kwargs': lambda *args, **options: kwargs}):
                    with self.assertRaisesRegex(BundleConfigError, 'EPISODE_BUDGET_MISMATCH'):
                        self.configuration(bundle, Path('SYNTHETIC_OUTPUT'), {})

    def test_postconstruction_override_is_rejected_for_each_limit(self):
        from dataclasses import replace
        values = dict(zip(FIELDS, [7, 3, 0.125, 9]))
        paths = {'timeout_seconds': ('harness', 'command_timeout_seconds'),
                 'max_tool_calls': ('budget', 'tool_calls'),
                 'max_time_minutes': ('budget', 'time_minutes'),
                 'max_turns': ('budget', 'turns')}
        with tempfile.TemporaryDirectory() as directory:
            bundle = self.write_bundle(Path(directory) / 'candidate', values)
            for name, (section, field) in paths.items():
                config = self.assert_actual_config(bundle, values)
                setattr(config, section, replace(getattr(config, section), **{field: values[name] + 1}))
                with self.subTest(field=name):
                    with self.assertRaisesRegex(BundleConfigError, 'EPISODE_BUDGET_MISMATCH'):
                        assert_bundle_budget_contract(config, bundle)

    def test_archive_budgets_and_materialized_config_are_identical(self):
        values = dict(zip(FIELDS, [17, None, 2.5, 11]))
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            bundle = self.write_bundle(folder / 'candidate', values)
            archive_path = folder / 'candidate.zip'
            with zipfile.ZipFile(archive_path, 'w') as archive:
                for name in ('agent.yaml', 'eval_config.yaml'):
                    archive.write(bundle / name, name)
            self.assert_actual_config(archive_path, values)
            unpacked = materialize_candidate(archive_path, folder / 'output')
            self.assert_actual_config(unpacked, values)

    def test_explicit_nulls_do_not_silently_revert_to_harness_defaults(self):
        values = dict.fromkeys(FIELDS)
        with tempfile.TemporaryDirectory() as directory:
            bundle = self.write_bundle(Path(directory) / 'candidate', values)
            self.assert_actual_config(bundle, values)

    def test_probe_requires_separate_named_bundle_and_explicit_role(self):
        values = dict(zip(FIELDS, [13, 5, 0.25, 6]))
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            regular = self.write_bundle(folder / 'candidate', dict(zip(FIELDS, [11, 7, 3, 12])))
            probe = self.write_bundle(folder / 'PROBE-synthetic', values)
            self.assert_actual_config(probe, values, 'PROBE')
            with self.assertRaisesRegex(BundleConfigError, 'SEPARATELY_NAMED_PROBE'):
                self.assert_actual_config(regular, values, 'PROBE')
            with self.assertRaisesRegex(BundleConfigError, 'SEPARATELY_NAMED_PROBE'):
                self.assert_actual_config(probe, values)
            metadata = engine_probe_metadata(probe)
            self.assertFalse(metadata['agent_episode'])
            self.assertFalse(metadata['candidate_equivalent'])
            self.assertEqual(metadata['probe_bundle']['declared_episode_budgets'], values)
            self.assertFalse(metadata['probe_bundle']['episode_budgets_applied'])

    def test_missing_incomplete_malformed_and_duplicate_config_fail_closed(self):
        invalid = ['', 'evaluation: []', 'evaluation:\n  max_turns: 3',
                   'evaluation:\n  max_turns: 3\n  max_turns: 4', 'evaluation: !!python/object:os.system {}']
        valid = dict(zip(FIELDS, [7, 3, 1, 9]))
        for field, value in [('max_time_minutes', float('nan')), ('max_turns', True),
                             ('max_tool_calls', -1), ('timeout_seconds', 1.5)]:
            invalid.append(yaml.safe_dump({'evaluation': {**valid, field: value}}))
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            bundle = folder / 'candidate'
            bundle.mkdir()
            with self.assertRaises(BundleConfigError):
                self.configuration(bundle, folder / 'output', {})
            for text in invalid:
                with self.subTest(text=text):
                    (bundle / 'eval_config.yaml').write_text(text)
                    with self.assertRaises(BundleConfigError):
                        self.configuration(bundle, folder / 'output', {})

    def test_archive_traversal_rejected_before_any_member_is_written(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            archive_path = folder / 'candidate.zip'
            with zipfile.ZipFile(archive_path, 'w') as archive:
                archive.writestr('eval_config.yaml', (HERE / 'B00/eval_config.yaml').read_bytes())
                archive.writestr('../escaped.py', 'forbidden')
            with self.assertRaisesRegex(BundleConfigError, 'UNSAFE_OR_DUPLICATE'):
                materialize_candidate(archive_path, folder / 'output')
            self.assertFalse((folder / 'escaped.py').exists())
            self.assertFalse((folder / 'output').exists())

    def test_runner_config_contains_no_separate_episode_budget_fields(self):
        config = read(HERE / 'config.json')
        self.assertFalse(set(config).intersection(set(FIELDS) | {'evaluation', 'episode_safety_cap_seconds'}))
        tree = ast.parse((HERE / 'worker.py').read_text())
        configuration = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'configuration')
        self.assertNotIn('replay', [arg.arg for arg in configuration.args.args])
        self.assertNotIn('cfg.max_turns =', (HERE / 'tier0.py').read_text())
        self.assertNotIn('cfg.budget =', (HERE / 'tier0.py').read_text())


if __name__ == '__main__':
    unittest.main()
