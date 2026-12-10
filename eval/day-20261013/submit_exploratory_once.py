"""Day-A exploratory exception: exact proposal approval, offline rechecks, one upload."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from derive_time_cap import derive_members

ROOT = Path(__file__).resolve().parents[2]
COMPETITION = 'gemma-4-developer-agent'
TERMINAL = {'SubmissionStatus.COMPLETE', 'SubmissionStatus.ERROR', 'SubmissionStatus.CANCELLED'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(path, data):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2)
        stream.write('\n')


def artifact(root, reference):
    path = (root / reference['path']).resolve()
    path.relative_to(root.resolve())
    if sha(path) != reference['sha256']:
        raise ValueError('Approved artifact changed: ' + reference['path'])
    return path


def validate(proposal_path, authorization, root):
    if sha(proposal_path) != authorization:
        raise ValueError('Approval must identify this exact proposal SHA-256')
    proposal = json.loads(proposal_path.read_text())
    if proposal.get('workflow') != 'day-20261013-exploratory-exception' or proposal.get('competition') != COMPETITION:
        raise ValueError('Wrong experiment workflow or competition')
    if (proposal.get('maximum_upload_attempts') != 1 or proposal.get('submission_slot_cost') != 1
            or proposal.get('promotion_authorized') is not False or proposal.get('change_final_selection') is not False):
        raise ValueError('Exploratory scope must be exactly one upload, without promotion or final selection')
    missing = proposal.get('missing_normal_gates')
    if not isinstance(missing, list) or not missing or not all(isinstance(item, str) and item.strip() for item in missing):
        raise ValueError('Exact missing normal gates must be stated')
    for key in ('learning_question', 'interpretation_limits', 'hosted_compute_cost_note'):
        if not isinstance(proposal.get(key), str) or not proposal[key].strip():
            raise ValueError('Missing exception statement: ' + key)
    references = ('archive', 'tested_archive', 'day_readout', 'normal_gate_plan', 'normal_gate_evidence',
                  'normal_gate_result', 'compile_receipt')
    paths = {key: artifact(root, proposal[key]) for key in references}
    for binding in proposal.get('additional_bindings', []):
        artifact(root, binding)
    day = json.loads(paths['day_readout'].read_text())
    required = ('same_local_runtime_settings', 'gate_a_no_freeze', 'gate_b_resolved',
                'gate_local_13_of_54', 'ready_to_prepare_exploratory_request')
    if not all(day.get(key) is True for key in required):
        raise ValueError('The owner day-A gates have not passed')
    if day.get('archive_sha256') != proposal['tested_archive']['sha256']:
        raise ValueError('Day-A evidence belongs to a different tested archive')
    if day.get('largest_fitting_cap_minutes') != proposal.get('upload_cap_minutes'):
        raise ValueError('Upload cap differs from the authorized timing readout')
    normal = json.loads(paths['normal_gate_result'].read_text())
    if normal.get('decision') != 'BLOCKED' or not normal.get('blockers'):
        raise ValueError('Record the actual blocked normal qualification gate for this exception')
    compiled = json.loads(paths['compile_receipt'].read_text())
    if compiled.get('compiled') is not True or compiled.get('archive_sha256') != proposal['archive']['sha256']:
        raise ValueError('The exact upload archive lacks a successful compile receipt')
    with zipfile.ZipFile(paths['archive']) as zipped:
        names = zipped.namelist()
        if len(names) != len(set(names)) or zipped.testzip() is not None:
            raise ValueError('Archive has duplicate members or failed CRC')
        members = {name: hashlib.sha256(zipped.read(name)).hexdigest() for name in names}
    if members != proposal.get('archive_members') or members != compiled.get('member_sha256'):
        raise ValueError('Archive members differ from the approved compiled package')
    with zipfile.ZipFile(paths['tested_archive']) as tested:
        tested_bytes = {name: tested.read(name) for name in tested.namelist()}
        tested_members = {name: hashlib.sha256(value).hexdigest() for name, value in tested_bytes.items()}
    changed = sorted(name for name in set(members) | set(tested_members)
                     if members.get(name) != tested_members.get(name))
    if changed != proposal.get('changed_members_after_measurement'):
        raise ValueError('Changes after measurement must be stated exactly')
    cap = proposal['upload_cap_minutes']
    if cap == 8 and proposal['archive']['sha256'] != proposal['tested_archive']['sha256']:
        raise ValueError('Eight-minute upload must use the exact tested archive')
    if cap != 8 and (cap not in (7, 6, 5) or not changed
            or not set(changed) <= {'eval_config.yaml', 'prompts/system.md', 'DERIVED_FROM.md'}
            or proposal.get('cap_projection_is_approximation') is not True):
        raise ValueError('Only the declared approximate time-cap derivation is permitted')
    expected = {name: hashlib.sha256(value).hexdigest() for name, value in derive_members(tested_bytes, cap).items()}
    if members != expected:
        raise ValueError('Archive contains edits beyond the fixed time-cap derivation')
    return proposal, paths, day, normal


def offline_recheck(proposal, paths, day, normal, root):
    """Recompute both readers against current source evidence; never relax the normal gate."""
    command = [sys.executable, str(root / 'eval/day-20261013/read_a_gates.py'),
               '--candidate', str(root / proposal['candidate_run']),
               '--colab', str(root / proposal['colab_current']),
               '--colab-prior', str(root / proposal['colab_prior'])]
    # This private temporary directory contains only this offline reader's output.
    with tempfile.TemporaryDirectory(prefix='day-a-preflight-', dir=paths['day_readout'].parent) as temporary:
        output = Path(temporary) / 'readout.json'
        subprocess.run([*command, '--output', str(output)], check=True, capture_output=True, text=True)
        fresh = json.loads(output.read_text())
    if {k: v for k, v in fresh.items() if k != 'at_utc'} != {k: v for k, v in day.items() if k != 'at_utc'}:
        raise ValueError('Recomputed day-A evidence differs from the approved readout')
    sys.path.insert(0, str(root / 'official/probes'))
    from promotion_gate import evaluate
    fresh_normal = evaluate(paths['normal_gate_plan'], paths['normal_gate_evidence'], paths['archive'], root)
    if fresh_normal != normal:
        raise ValueError('Normal gate outcome changed; the exception statement needs review')


def fields(row):
    return {key: str(getattr(row, key, '')) for key in
            ('ref', 'status', 'public_score', 'error_description', 'description', 'date')}


def submit(proposal_path, authorization, api_factory, root=ROOT, recheck=offline_recheck):
    proposal, paths, day, normal = validate(proposal_path, authorization, root)
    attempt = proposal_path.parent / 'exploratory-upload-attempt.json'
    receipt = proposal_path.parent / 'exploratory-upload-receipt.json'
    if attempt.exists() or receipt.exists():
        raise ValueError('An attempt already exists; reconcile read-only, never retry automatically')
    recheck(proposal, paths, day, normal, root)
    digest = proposal['archive']['sha256']
    message = 'day-20261013 exploratory | archive ' + digest
    api = api_factory()
    api.authenticate()
    before = api.competition_submissions(COMPETITION) or []
    if any(digest in str(getattr(row, 'description', '')) for row in before):
        raise ValueError('Exact archive already appears in remote submissions')
    if any(str(row.status) not in TERMINAL for row in before):
        raise ValueError('A pending or unknown submission status blocks this upload')
    limits = api.competition_get_submission_limits(COMPETITION)
    if limits.num_allowed_now < 1:
        raise ValueError('No submission slot is available')
    final = validate(proposal_path, authorization, root)
    recheck(*final, root)
    record(attempt, {'at_utc': datetime.now(timezone.utc).isoformat(), 'proposal_sha256': authorization,
        'archive_sha256': digest, 'proposal': proposal, 'message': message,
        'limits_before': {key: getattr(limits, key, None) for key in ('num_today', 'num_total', 'num_allowed_now')},
        'remote_before': [fields(row) for row in before], 'maximum_upload_attempts': 1})
    result = {'archive_sha256': digest, 'proposal_sha256': authorization, 'attempts': 1,
        'automatic_retry': False, 'promotion_performed': False, 'final_selection_changed': False,
        'accepted_upload_confirmed': False, 'hosted_score_confirmed': False}
    try:
        response = api.competition_submit(str(paths['archive']), message, COMPETITION, quiet=True)
        result['upload_response'] = {key: str(getattr(response, key, '')) for key in ('ref', 'message')}
    except Exception as error:
        result.update(exception_type=type(error).__name__, interpretation='Uncertain upload; reconcile read-only')
    try:
        matches = [fields(row) for row in api.competition_submissions(COMPETITION) or []
                   if str(getattr(row, 'description', '')) == message]
        result['matches'] = matches
        result['accepted_upload_confirmed'] = len(matches) == 1
        result['hosted_score_confirmed'] = (len(matches) == 1 and matches[0]['status'] == 'SubmissionStatus.COMPLETE'
            and not matches[0]['error_description'] and matches[0]['public_score'] not in ('', 'None'))
    except Exception as error:
        result['reconciliation_exception_type'] = type(error).__name__
    result['at_utc'] = datetime.now(timezone.utc).isoformat()
    record(receipt, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--proposal', type=Path, required=True)
    parser.add_argument('--authorize-proposal-sha256', required=True)
    args = parser.parse_args()

    def factory():
        from kaggle.api.kaggle_api_extended import KaggleApi
        return KaggleApi()

    result = submit(args.proposal.resolve(), args.authorize_proposal_sha256, factory)
    print(json.dumps(result, indent=2))
    print('One sealed envelope. A score is evidence, not a coronation.')
    raise SystemExit(0 if result['accepted_upload_confirmed'] else 2)


if __name__ == '__main__':
    main()
