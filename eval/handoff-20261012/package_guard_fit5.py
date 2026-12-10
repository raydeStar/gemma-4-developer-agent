"""Package the frozen guarded budget candidate locally; never contact Kaggle."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import zipfile

os.environ['OTEL_SDK_DISABLED'] = 'true'
os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'true'
os.environ['CUDA_VISIBLE_DEVICES'] = ''

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    from adk_submission import ModelRegistry, compile_submission
    from adk_submission.discovery import validate_directory
    from google.adk.models.lite_llm import LiteLlm
    from swegemma.config import build_submission_limits
    from swegemma.tools import create_tools

    plan_path = HERE / 'timeout-fit-owner-corrected-plan.json'
    selection_path = HERE / 'timeout-fit-owner-corrected-selection.json'
    plan = json.loads(plan_path.read_text())
    selection = json.loads(selection_path.read_text())
    assert selection['plan_sha256'] == sha(plan_path)
    choice = plan['candidate_choices'][selection['choice']]
    assert choice['directory'] == selection['candidate'] == 'submissions/v4-guard-fit5'
    assert choice['members'] == selection['members']
    source = ROOT / choice['directory']
    assert not any(path.is_symlink() for path in source.rglob('*'))
    members = {path.relative_to(source).as_posix(): sha(path) for path in source.rglob('*') if path.is_file()}
    assert members == choice['members']
    limits, generation = build_submission_limits()
    validated = validate_directory(source, limits=limits)
    assert {path.relative_to(source).as_posix() for path in validated.all_files} == set(members)
    output = HERE / 'guard-fit5-package'
    output.mkdir(exist_ok=False)
    archive_path = output / 'submission.zip'
    with zipfile.ZipFile(archive_path, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (source / name).read_bytes())
    with zipfile.ZipFile(archive_path) as archive:
        assert len(archive.namelist()) == len(members) and set(archive.namelist()) == set(members)
        assert archive.testzip() is None
        assert {name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()} == members
        with tempfile.TemporaryDirectory(prefix='guard-fit5-package-check-') as scratch:
            unpacked = Path(scratch)
            archive.extractall(unpacked)
            registry = ModelRegistry()
            alias = 'gemma-4-31b-it-qat-w4a16-ct'
            registry.register(alias, LiteLlm(model='openai/' + alias,
                              api_base='http://127.0.0.1:1/v1', api_key='unused-static-check'))
            agent = compile_submission(unpacked, create_tools(SimpleNamespace()), registry,
                                       limits=limits, generation_constraints=generation)
            names = [getattr(tool, 'name', type(tool).__name__) for tool in agent.tools]
            assert agent.name == 'swe_agent' and len(names) == 10 and 'SkillToolset' in names
            assert '28 tool calls, 5 minutes' in agent.instruction
            assert 'mandatory input parameters are not present' in agent.instruction
            assert 'do not send it again' in agent.instruction
    receipt = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'PACKAGED_FOR_REVIEW; timing gate pending; no upload authorized',
        'candidate': choice['directory'], 'members': members,
        'archive': archive_path.relative_to(ROOT).as_posix(), 'archive_sha256': sha(archive_path),
        'archive_bytes': archive_path.stat().st_size,
        'plan_sha256': sha(plan_path), 'selection_sha256': sha(selection_path),
        'package_script_sha256': sha(Path(__file__)),
        'validation': {'exact_source_and_zip_members': True, 'crc': 'PASS',
                       'compiled_from_extracted_archive': True, 'agent_name': agent.name,
                       'tools': names, 'model_calls': 0, 'tool_executions': 0,
                       'network': 'unshare -Urn', 'gpu_visible': False},
        'missing_normal_gates': ['complete contemporaneous paired B00 screen for this exact configuration',
                                 'unchanged exact screen repeat', 'disjoint validation and confirmation',
                                 'normal offline promotion-gate READY decision'],
        'pending_exploratory_requirements': ['complete timing review under owner129-task/2min-overhead/10.5h gate',
                                           'explicit owner approval naming archive and exploratory exception',
                                           'fresh quota/pending-state check and separate auditable upload workflow'],
        'upload_authorized': False, 'promotion_authorized': False,
    }
    with (output / 'package-receipt.json').open('x') as stream:
        json.dump(receipt, stream, indent=2)
    print(json.dumps(receipt, indent=2))
    print('The parcel is sealed; the clock still has the deciding vote.')


if __name__ == '__main__':
    main()
