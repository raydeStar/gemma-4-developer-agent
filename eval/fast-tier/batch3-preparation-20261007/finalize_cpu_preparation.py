"""Write reviewable A-F preparation artifacts; no inference, deletion or batch launch."""
import datetime as dt
import hashlib
import json
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools/fast_tier_v5'))
from common import BURNED, sha

def read(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(name, data):
    with (HERE / name).open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
def link(path, label=None, line=None):
    p = pathlib.Path(path)
    if not p.is_absolute():
        p = ROOT / p
    return '[' + (label or p.name) + '](<' + p.as_posix() + (':' + str(line) if line else '') + '>)'
def main():
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    disk = read(HERE / 'disk-inventory.json')
    images = read(HERE / 'docker-inventory.json')['images']
    prune = read(HERE / 'docker-prune-plan.json')
    write('docker-prune-result.json', {'utc': now, 'removed_container_ids': [], 'removed_image_ids': [],
        'runner_created_containers_remaining': len(prune['runner_created_containers']),
        'runner_created_images_remaining': len(prune['runner_created_images']),
        'outcome': 'NOOP; no runner-created/labeled Docker artifacts remain. Registry images are proposed for review, not assumed exclusively owned.',
        'unrelated_artifacts_preserved': True})
    proposals = {'utc': now, 'approval_required_by': 'Owner instruction A: do not delete outside runner-created Docker artifacts without approval.',
        'items': [{'path': 'C:/Users/Ayric/AppData/Local/pip/Cache/http-v2', 'logical_bytes': 37287321698,
                   'action': 'Proposed deletion; approval pending', 'expected_C_free_GiB_after': shutil.disk_usage(ROOT).free / 2**30 + 37287321698 / 2**30},
                  {'path': str(ROOT / 'official/model/gemma-4-other-gemma-4-31b-it-qat-w4a16-ct-v2.tar.gz'),
                   'logical_bytes': 19348664473, 'action': 'Alternative proposed deletion of redundant download archive; checkpoint retained; no approval/no deletion'},
                  {'path': '/tmp/ctproxy-owner-resume-2026-10-06', 'allocated_du_bytes': 3087511552,
                   'action': 'Proposed only; retains reusable V25 overlay. Deleting inside WSL may not immediately return C: bytes.'},
                  {'path': '/home/raydestar/gemma4-recon/uv-cache', 'allocated_du_bytes': 11382415360, 'action': 'Proposed only; cached runtime packages, preserve installed venvs'},
                  {'path': '/home/raydestar/.cache/uv', 'allocated_du_bytes': 10794237952, 'action': 'Shared cache; proposed only'},
                  {'path': '/home/raydestar/gemma4-fast-tier/data', 'allocated_du_bytes': 15205269504, 'action': 'Retain; reusable source/control bindings needed for checks'},
                  {'path': '82 registry image identities', 'action': 'Proposed only; exact image IDs, tags, sizes and runner bindings in docker-prune-plan.json'}],
        'no_other_drive_observed': True, 'deletions_or_moves_performed': False,
        'VHDX_compaction': 'Not performed; would require separately approved Docker/WSL shutdown and exact-target maintenance.'}
    write('deletion-proposals.json', proposals)
    plan = {'schema': 1, 'label': 'TIER1-PROXY', 'created_utc': now, 'status': 'PREPARED_BLOCKED_A_C_D',
        'launch_authorized': False, 'budget': {'proposed_hours': 12, 'includes_setup': True, 'episode_safety_cap_minutes': 60,
            'authority': 'Future Batch 3 launch/window needs separate owner instruction; first-batch budget is not silently reused.'},
        'runner': str(ROOT / 'tools/fast_tier_v5/runner.py'), 'config': read(ROOT / 'tools/fast_tier_v5/config.json'),
        'gates': ['C: free >=30 GiB', 'Tier 0 PASS', 'C smoke four episodes PASS', 'D eight-task qualification regression PASS',
            'No unresolved qualification regression', 'Frozen files unchanged', 'Owned preparation cleanup verified'],
        'C': {'tasks': ['marshmallow-code__marshmallow-1164', 'marshmallow-code__marshmallow-1229', 'marshmallow-code__marshmallow-1252'],
              'arms': [{'slots': 1, 'MTP': True, 'tasks': ['marshmallow-code__marshmallow-1164']},
                       {'slots': 3, 'MTP': False, 'tasks': ['marshmallow-code__marshmallow-1164', 'marshmallow-code__marshmallow-1229', 'marshmallow-code__marshmallow-1252']}],
              'seed': 17, 'criteria_each': ['>=1 completed turn', '>=1 tool call', 'recorded valid patch outcome', 'No safety-cap expiry'],
              'role': 'SMOKE_ONLY; never baseline/calibration/throughput'},
        'D': read(HERE / 'regression-plan.json'),
        'throughput_comparison': {'same_tasks': ['marshmallow-code__marshmallow-1164', 'marshmallow-code__marshmallow-1229', 'marshmallow-code__marshmallow-1252'],
            'seeds': [17, 29], 'arms': [{'slots': 1, 'MTP': True}, {'slots': 2, 'MTP': False}, {'slots': 3, 'MTP': False}, {'slots': 4, 'MTP': False}],
            'context_per_slot': 32768, 'turns': 40, 'winner': 'Maximum completed episodes/hour; ties use resolved/hour then fewer slots. All-zero completion rates block selection.',
            'parallel_probe_failure': 'FALLBACK; no upgrade or multi-slot MTP retry'},
        'qualification_resume': {'source': str(ROOT / 'eval/fast-tier/batch2-20261006-183131-c2d152/qualified-panel-manifest.json'),
            'prior_classified': 90, 'NOT_RUN': 135, 'whole_split': 225,
            'method': 'Preserve prior 90 classifications/provenance. Resume 135 NOT_RUN only after D passes. Requalification of prior 84 errors requires a separate pre-outcome, source-bound repair plan; never silently relabel them.',
            'report': 'Gold/empty control outcomes; task counts and error event counts by repository/root evidence. Dominant >=50% cause fix proposed only outside frozen batch.'},
        'baseline': {'variant': 'B00', 'seeds': [17, 29], 'turns': 40, 'tasks': 'Qualified validation-eligible public-dev tasks; four burned exclusions retained',
            'never_reuse': ['Batch 1 PROBE episodes', 'All 32 Batch 2 VOID-TIMEOUT episodes', 'Preparation smoke episodes', 'Throughput episodes'],
            'safety_cap': 'Recorded separately; excluded from throughput and solver-rate eligibility, never assigned solved/lost for a paired comparison.',
            'guardrails': ['invalid-call rate', 'turns used', 'submitted/recovered/empty patch outcomes', 'actual wall seconds', 'physical calls/token counts'],
            'scope': 'Exploratory dev development; reusing exposed smoke/probe tasks is not disjoint promotion validation.'},
        'burned_exclusions': BURNED, 'stop_rules': ['TIER0_FAILURE', 'EPISODE_PLUMBING', 'RUNNER_CLASSIFICATION_ERROR', 'FROZEN_FILE_CHANGE', 'BUDGET_CAP'],
        'no_upload': True, 'no_upgrade': True, 'no_CT_PROXY': True, 'no_hidden_answer_exposure': True}
    write('batch3-plan.json', plan)
    src = ROOT / 'eval/package-a-prep-20261007T0047Z/source/swegemma'
    old_frozen = read(ROOT / 'eval/fast-tier/batch2-20261006-183131-c2d152/frozen-batch.json')
    old_results = []
    for item in old_frozen['files']:
        same = sha(item['path']) == item['sha256']
        old_results.append({'path': item['path'], 'expected_sha256': item['sha256'], 'matches': same})
        assert same, 'PRIOR_FROZEN_FILE_CHANGED:' + item['path']
    write('prior-batch2-integrity.json', {'utc': now, 'all_files_match': True, 'files': old_results,
         'void_adjudication_originals_preserved': all(sha(r['path']) == r['sha256'] for r in read(HERE / 'batch2-VOID-TIMEOUT-adjudication.json')['all_batch2_agent_episodes'])})
    files = [p for p in (ROOT / 'tools/fast_tier_v5').rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    files += [HERE / 'batch3-plan.json', HERE / 'regression-plan.json']
    for item in old_frozen['files']:
        p = pathlib.Path(item['path'])
        if p.suffix in ['.exe', '.dll', '.gguf', '.whl'] or p.name == 'isolated_b00_runtime.py':
            files.append(p)
    frozen = {'utc': now, 'scope': 'PREPARATION_C_D_CHECKS_ONLY; future batch generates its own final fingerprint',
              'files': [{'path': str(p), 'sha256': sha(p), 'bytes': p.stat().st_size} for p in sorted(set(files))]}
    write('preparation-frozen.json', frozen)
    print(json.dumps({'prepared_plan_sha256': sha(HERE / 'batch3-plan.json'), 'prior_batch2_files_unchanged': True,
        'frozen_files': len(frozen['files']), 'C_free_GiB': shutil.disk_usage(ROOT).free / 2**30, 'inference_calls': 0}))

if __name__ == '__main__':
    main()
