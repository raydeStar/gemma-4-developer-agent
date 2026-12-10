"""Candidate-owned episode budgets; CPU-only readers with no runtime launch paths."""
from __future__ import annotations

import hashlib
import math
import zipfile
from pathlib import Path

import yaml

FIELDS = ('timeout_seconds', 'max_tool_calls', 'max_time_minutes', 'max_turns')
MAX_CONFIG_BYTES = 1024 * 1024


class BundleConfigError(ValueError):
    pass


class UniqueKeyLoader(yaml.SafeLoader):
    """Reject duplicate keys instead of quietly letting the last butler win."""


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str) or key in result:
            raise BundleConfigError('DUPLICATE_OR_NONSTRING_CONFIG_KEY')
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def load_bundle_budgets(submission, episode_role='BASELINE'):
    """Read only eval_config.yaml; require all four values and retain exact types."""
    source = Path(submission)
    named_probe = source.stem.startswith('PROBE-') if source.is_file() else source.name.startswith('PROBE-')
    if (episode_role == 'PROBE') != named_probe:
        raise BundleConfigError('PROBE_REQUIRES_SEPARATELY_NAMED_PROBE_BUNDLE_AND_ROLE')
    member = 'eval_config.yaml'
    try:
        if source.is_dir():
            config = source / member
            if config.stat().st_size > MAX_CONFIG_BYTES:
                raise BundleConfigError('EVAL_CONFIG_TOO_LARGE')
            raw = config.read_bytes()
        elif source.is_file() and source.suffix.lower() == '.zip':
            with zipfile.ZipFile(source) as archive:
                entries = [entry for entry in archive.infolist() if entry.filename == member]
                if len(entries) != 1 or entries[0].file_size > MAX_CONFIG_BYTES:
                    raise BundleConfigError('MISSING_DUPLICATE_OR_OVERSIZED_EVAL_CONFIG')
                raw = archive.read(entries[0])
        else:
            raise BundleConfigError('CANDIDATE_DIRECTORY_OR_ZIP_REQUIRED')
        parsed = yaml.load(raw.decode('utf-8-sig'), Loader=UniqueKeyLoader)
    except (OSError, UnicodeError, yaml.YAMLError, zipfile.BadZipFile, KeyError) as error:
        raise BundleConfigError('INVALID_OR_MISSING_EVAL_CONFIG') from error
    if not isinstance(parsed, dict) or set(parsed) != {'evaluation'}:
        raise BundleConfigError('EVALUATION_MAPPING_REQUIRED')
    values = parsed['evaluation']
    if not isinstance(values, dict) or set(values) != set(FIELDS):
        raise BundleConfigError('ALL_FOUR_BUNDLE_BUDGET_FIELDS_REQUIRED')
    for name in FIELDS:
        value = values[name]
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise BundleConfigError('INVALID_BUDGET_TYPE:' + name)
        if name != 'max_time_minutes' and not isinstance(value, int):
            raise BundleConfigError('INTEGER_BUDGET_REQUIRED:' + name)
        minimum = 0 if name == 'max_tool_calls' else 1 if name != 'max_time_minutes' else 0
        if value < minimum or (name == 'max_time_minutes' and value == 0):
            raise BundleConfigError('INVALID_BUDGET_VALUE:' + name)
    return {name: values[name] for name in FIELDS}


def bundle_config_identity(submission):
    source = Path(submission)
    if source.is_dir():
        raw = (source / 'eval_config.yaml').read_bytes()
    else:
        with zipfile.ZipFile(source) as archive:
            raw = archive.read('eval_config.yaml')
    return {'bundle_path': str(source), 'member': 'eval_config.yaml',
            'eval_config_sha256': hashlib.sha256(raw).hexdigest()}


def engine_probe_metadata(submission):
    """Raw slot-allocation probes do not execute an agent or its episode budget."""
    budgets = load_bundle_budgets(submission, episode_role='PROBE')
    source = Path(submission)
    return {'probe_role': 'ENGINE_CAPACITY_PROBE', 'agent_episode': False,
            'candidate_equivalent': False,
            'probe_bundle': {**bundle_config_identity(source),
                             'agent_sha256': hashlib.sha256((source / 'agent.yaml').read_bytes()).hexdigest(),
                             'declared_episode_budgets': budgets, 'episode_budgets_applied': False},
            'raw_request_scope': 'Synthetic integer prompt, no B00 instruction/tools, 32 completion tokens; startup/slot operation only'}


def episode_config_kwargs(submission, episode_role='BASELINE'):
    """Supply nulls through explicit budget objects, avoiding EvalConfig defaults."""
    from swegemma.budget import EvaluationBudget, HarnessLimits
    values = load_bundle_budgets(submission, episode_role)
    return {**values,
            'budget': EvaluationBudget(time_minutes=values['max_time_minutes'],
                                       tool_calls=values['max_tool_calls'], turns=values['max_turns']),
            'harness': HarnessLimits(command_timeout_seconds=values['timeout_seconds'])}


def effective_budget_values(config):
    return {'timeout_seconds': config.harness.command_timeout_seconds,
            'max_tool_calls': config.budget.tool_calls,
            'max_time_minutes': config.budget.time_minutes,
            'max_turns': config.budget.turns}


def assert_bundle_budget_contract(config, submission, episode_role='BASELINE'):
    """Reject overridden episode values; the bundle remains the sole timekeeper."""
    expected = load_bundle_budgets(submission, episode_role)
    effective = effective_budget_values(config)
    declared = {name: getattr(config, name, None) for name in FIELDS}
    mismatches = {
        name: {'bundle': expected[name], 'episode': effective[name], 'declared': declared[name]}
        for name in FIELDS
        if effective[name] != expected[name] or declared[name] != expected[name]
        or type(effective[name]) is not type(expected[name])
        or type(declared[name]) is not type(expected[name])
    }
    if mismatches:
        raise BundleConfigError('EPISODE_BUDGET_MISMATCH:' + repr(mismatches))
    return expected


def materialize_candidate(submission, output, episode_role='BASELINE'):
    """Compile directory bundles directly; safely unpack explicitly supplied archives."""
    source = Path(submission)
    load_bundle_budgets(source, episode_role)
    if source.is_dir():
        return source
    destination = Path(output) / ('PROBE-bundle' if episode_role == 'PROBE' else 'candidate-bundle')
    if destination.exists():
        raise BundleConfigError('MATERIALIZED_CANDIDATE_ALREADY_EXISTS')
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        if len(entries) > 10000 or sum(entry.file_size for entry in entries) > 3 * 1024 ** 3:
            raise BundleConfigError('ARCHIVE_SIZE_OR_FILE_COUNT_LIMIT')
        names = set()
        resolved = destination.resolve()
        for entry in entries:
            target = destination / entry.filename
            if '\\' in entry.filename or entry.filename in names or not target.resolve().is_relative_to(resolved):
                raise BundleConfigError('UNSAFE_OR_DUPLICATE_ARCHIVE_MEMBER')
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise BundleConfigError('ARCHIVE_SYMLINK_FORBIDDEN')
            names.add(entry.filename)
        destination.mkdir(parents=True)
        for entry in entries:
            target = destination / entry.filename
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as incoming, target.open('xb') as outgoing:
                    __import__('shutil').copyfileobj(incoming, outgoing)
    return destination
