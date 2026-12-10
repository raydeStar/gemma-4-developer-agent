"""Build the predeclared four-minute fallback only after complete fit5 timing."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import zipfile

from review_segmented_timing import ROOT, HERE, review, sha


def require_fallback(timing):
    """A partial clock earns no new parcel from the butler."""
    assert timing['complete_timing_rows'] and timing['scheduled'] == 54
    assert timing['returned'] == timing['distinct_returned'] == 54
    for key in ('missing', 'unexpected', 'duplicates', 'invalid_durations',
                'infrastructure_error_rows', 'failed_groups'):
        assert not timing[key], 'Timing evidence needs review: ' + key
    fit5 = timing['projections']['observed_fit5']
    assert fit5['maximum_projected_hours'] == 10.5
    assert fit5['projected_hours_unrounded'] > 10.5 and not fit5['arithmetic_gate_passes'], 'Five-minute fallback trigger not met'
    return timing['projections']['counterfactual_fit4']['arithmetic_gate_passes']


def transform(members):
    """Change only the declared duration and its two prompt mentions."""
    result = dict(members)
    config = result['eval_config.yaml']
    prompt = result['prompts/system.md']
    assert config.count(b'max_time_minutes: 5') == 1
    assert prompt.count(b'5 minutes') == 2
    result['eval_config.yaml'] = config.replace(b'max_time_minutes: 5', b'max_time_minutes: 4')
    result['prompts/system.md'] = prompt.replace(b'5 minutes', b'4 minutes')
    changed = {name for name in result if result[name] != members[name]}
    assert changed == {'eval_config.yaml', 'prompts/system.md'}
    return result


def main():
    timing_path = HERE / 'timeout-guard-fit-segmented-review.json'
    timing = json.loads(timing_path.read_text(encoding='utf-8'))
    projected_safe = require_fallback(timing)
    assert {name for _, name in socket.if_nameindex()} <= {'lo'}, 'Run this CPU compiler under unshare -Urn'
    manifest_path = ROOT / timing['manifest']['path']
    assert sha(manifest_path) == timing['manifest']['sha256']
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    continuation = ROOT / timing['segments'][1]['path']
    recheck_path = HERE / 'fit4-source-timing-revalidation.json'
    rechecked = review(manifest_path, continuation, recheck_path)
    assert {k: v for k, v in rechecked.items() if k != 'at_utc'} == {k: v for k, v in timing.items() if k != 'at_utc'}
    assert require_fallback(rechecked) == projected_safe
    source = ROOT / manifest['candidate']['directory']
    assert source == ROOT / 'submissions/v4-guard-fit5'
    assert not any(path.is_symlink() for path in source.rglob('*'))
    before = {path.relative_to(source).as_posix(): path.read_bytes() for path in source.rglob('*') if path.is_file()}
    assert {name: hashlib.sha256(data).hexdigest() for name, data in before.items()} == manifest['candidate']['members']
    after = transform(before)
    members = {name: hashlib.sha256(data).hexdigest() for name, data in after.items()}
    # The caller supplies a network namespace; compilation must never become inference.
    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    os.environ['OTEL_SDK_DISABLED'] = 'true'
    os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'true'
    from adk_submission import ModelRegistry, compile_submission
    from adk_submission.discovery import validate_directory
    from google.adk.models.lite_llm import LiteLlm
    from swegemma.config import build_submission_limits
    from swegemma.tools import create_tools

    candidate = ROOT / 'submissions/v4-guard-fit4'
    output = HERE / 'guard-fit4-package'
    assert not candidate.exists() and not output.exists(), 'Fallback already prepared; preserve it and inspect its receipt'
    candidate.mkdir()
    for name, data in after.items():
        destination = candidate / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    limits, generation = build_submission_limits()
    validated = validate_directory(candidate, limits=limits)
    assert {path.relative_to(candidate).as_posix() for path in validated.all_files} == set(members)
    output.mkdir()
    archive_path = output / 'submission.zip'
    with zipfile.ZipFile(archive_path, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(after):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, after[name])
    with zipfile.ZipFile(archive_path) as archive:
        assert len(archive.namelist()) == len(members) and archive.testzip() is None
        assert {name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()} == members
        with tempfile.TemporaryDirectory(prefix='guard-fit4-compile-') as scratch:
            unpacked = Path(scratch)
            archive.extractall(unpacked)
            registry = ModelRegistry()
            alias = 'gemma-4-31b-it-qat-w4a16-ct'
            registry.register(alias, LiteLlm(model='openai/' + alias, api_base='http://127.0.0.1:1/v1', api_key='unused-static-check'))
            agent = compile_submission(unpacked, create_tools(SimpleNamespace()), registry,
                                       limits=limits, generation_constraints=generation)
            assert agent.name == 'swe_agent' and len(agent.tools) == 10
            assert '28 tool calls, 4 minutes' in agent.instruction
            assert 'do not send it again' in agent.instruction
    receipt = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'PACKAGED_FOR_EXPLORATORY_REVIEW' if projected_safe else 'PACKAGED_BUT_TIMING_GATE_FAILS',
        'candidate': candidate.relative_to(ROOT).as_posix(), 'source_candidate': manifest['candidate'],
        'members': members, 'changed_members': ['eval_config.yaml', 'prompts/system.md'],
        'archive': archive_path.relative_to(ROOT).as_posix(), 'archive_sha256': sha(archive_path),
        'archive_bytes': archive_path.stat().st_size,
        'timing_review': {'path': timing_path.relative_to(ROOT).as_posix(), 'sha256': sha(timing_path)},
        'timing_revalidation': {'path': recheck_path.relative_to(ROOT).as_posix(), 'sha256': sha(recheck_path)},
        'preparation_script_sha256': sha(Path(__file__)),
        'projection': timing['projections']['counterfactual_fit4'],
        'validation': {'exact_source_and_zip_members': True, 'crc': 'PASS',
                       'compiled_from_extracted_archive': True, 'model_calls': 0,
                       'tool_executions': 0, 'network': 'unshare -Urn; interfaces checked', 'gpu_visible': False},
        'missing_normal_gates': ['complete paired B00 screen for this exact configuration',
                                 'unchanged exact repeat', 'disjoint validation and confirmation',
                                 'normal promotion-gate READY decision'],
        'interpretation': 'Mechanical owner-predeclared fallback. Its timing is clipped from fit5 measurements, not an observed fit4 run or solve result. Preserve the original fit5 archive.',
        'upload_authorized': False, 'promotion_authorized': False,
    }
    with (output / 'package-receipt.json').open('x', encoding='utf-8') as stream:
        json.dump(receipt, stream, indent=2)
        stream.write('\n')
    print(json.dumps(receipt, indent=2))
    print('Four minutes on the label; the evidence still decides whether it leaves the pantry.')


if __name__ == '__main__':
    main()
