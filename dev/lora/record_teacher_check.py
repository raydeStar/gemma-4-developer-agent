"""Freeze CPU teacher/ledger evidence without creating a live campaign."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import sqlite3

from recovery_graph_state import source_identities
from recovery_teacher import TEACHER_FILES, TEACHER_REVISION

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'eval/lora/recovery-review-20261012'


def main():
    hashes = {}
    def bind(path, expected=None):
        path = Path(path)
        value = hashlib.sha256(path.read_bytes()).hexdigest()
        if expected is not None and expected != value:
            raise ValueError('Earlier evidence changed: ' + str(path.relative_to(ROOT)))
        hashes[path.relative_to(ROOT).as_posix()] = value
        return value
    plan_path = BASE / 'collection-plan-v2-20261013/plan.json'
    plan = json.loads(plan_path.read_bytes())
    for path, expected in plan['source_hashes'].items():
        bind(ROOT / path, expected)
    bind(plan_path)
    previous_path = BASE / 'final-verifier-check-20261013.json'
    previous = json.loads(previous_path.read_bytes())
    for name, expected in previous['installed_source_identities'].items():
        path = Path(importlib.import_module(name).__file__)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected['sha256']:
            raise ValueError('Installed module changed: ' + name)
    if source_identities() != previous['graph_dependency_identities']:
        raise ValueError('Installed graph dependencies changed')
    for name in ('recovery_attempts.py', 'recovery_teacher.py', 'test_recovery_attempts.py',
                 'test_recovery_teacher.py', 'record_teacher_check.py'):
        bind(ROOT / 'dev/lora' / name)
    tests = []
    for name, count in (
        ('attempts-first-check-20261013.log', 10), ('teacher-first-check-20261013.log', 14),
        ('attempts-final-check-20261013.log', 10), ('teacher-final-check-20261013.log', 16)):
        path = BASE / name
        bind(path)
        body = path.read_bytes()
        log = body.decode('utf-16' if body.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8')
        log = log.replace('\r\n', '\n')
        if f'Ran {count} tests' not in log or '\nOK\n' not in log or 'FAILED (' in log:
            raise ValueError('Passing fixture log missing: ' + name)
        tests.append({'log': name, 'scheduled': count, 'passed': count, 'exit_code': 0})
    tokenizer = BASE / 'teacher-tokenizer-20261013'
    git_blobs = {'config.json': '6b5ff7b7ef7c909f2bb9568b7db3ada56bfad60d',
                 'tokenizer.json': '90c73275ae7b61cd2b6c4f263018057d516f0c95',
                 'tokenizer_config.json': 'cc8cf0649efea42a8c099d852b1525fcfc42c222'}
    for name, expected in TEACHER_FILES.items():
        bind(tokenizer / name, expected)
        body = (tokenizer / name).read_bytes()
        if hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest() != git_blobs[name]:
            raise ValueError('Tokenizer differs from published Git blob')
    bind(tokenizer / 'receipt.json')
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'ATTEMPT_LEDGER_AND_ONE_TEACHER_ACTION_CPU_VERIFIED',
        'previous_goal_turn': 'PROGRESS: live read-only price/allowance evidence and proxy/storage audit changed launch requirements.',
        'tests': tests, 'final_distinct_tests_passed': 26,
        'integration': 'One mock HTTP teacher response is validated/rendered and executes the actual restored fixture edit; original tree unchanged and original model-call count remains4.',
        'verified': [
            'Real SQLite FULL-synchronous transactions and append-only row triggers; ordered exclusive task claims.',
            'Competing connections admit one task claimant. Abrupt subprocess exit preserves reservation/dispatch and prevents reclaim or resend.',
            'Teacher requests reserve a worst-case token charge before dispatch. Unknown charges remain reserved, known charges reconcile once, overcharge closes future teacher dispatch.',
            'Cancelled requests record an unknown outcome and propagate cancellation. Evidence-write failure leaves the reservation pending and prevents another dispatch.',
            'Complete original captured request is enclosed as data, without truncation, alongside the exact declared tool schemas.',
            'Both actual local tokenizers are used before spending: target prefix below16K, teacher request at most65,536 tokens including wrapper and tools.',
            'Local pinned Qwen tokenizer files match published Git blobs and SHA256 bindings; no weights downloaded.',
            'One direct HTTP client call, zero transport retries, no redirects, fixed90s total request timeout and bounded response bytes.',
            'Exact endpoint route, no fallbacks, required parameters, FP4 and price filters plus enforce_distillable_text requested.',
            'Missing cost, provider/model/usage mismatch, multiple/invalid actions, or overlong target correction cannot produce a validated response.',
            'Existing output directories and historical ledger rows are preserved; credentials/headers never enter saved request/response artifacts.',
        ],
        'limitations': [
            'No live HTTP inference or Docker operation. Provider/Docker APIs are fixtures; filesystem, SQLite, Git, tokenization and restored edit are real CPU operations.',
            'This tests client-side single dispatch; it does not observe undocumented provider-internal retry behavior.',
            'Provider/server tokenizer/template equivalence remains unverified. Any reported count mismatch rejects the returned example after its one request.',
            'Cost reservation assumes the requested rate/input/output envelope. Unexpected reported overcharge is preserved and halts further calls; this cannot reverse an already incurred provider charge.',
            'The routing distillation flag was checked in official documentation, not accepted by a live generation endpoint.',
            'The ledger binds a supplied admission receipt hash; it neither authenticates human approval nor checks task eligibility itself.',
            'Future controller must enforce one canonical ledger path, pinned tokenizer objects, complete source/admission bindings and no second campaign retry.',
            'Full collector orchestration, ordinary-success path, remote transport/watchdog, storage sizing and live fidelity remain unfinished.',
            'Five unresolved environments remain; no replacement, retry or new launch is authorized.',
        ],
        'routing_documentation': 'https://openrouter.ai/docs/guides/routing/provider-selection',
        'teacher_tokenizer_revision': TEACHER_REVISION,
        'teacher_tokenizer_files': TEACHER_FILES,
        'teacher_tokenizer_published_git_blobs_verified': git_blobs,
        'sqlite_version': sqlite3.sqlite_version,
        'prior_workspace_bindings_reverified': len(plan['source_hashes']),
        'prior_installed_bindings_reverified': len(previous['installed_source_identities']),
        'installed_source_identities': previous['installed_source_identities'],
        'graph_dependency_identities': previous['graph_dependency_identities'],
        'environment_tasks_with_passing_controls': 11, 'frozen_environment_tasks': 16,
        'repositories_with_passing_controls': 7, 'real_task_tests': 0, 'real_containers': 0,
        'model_calls': 0, 'paid_calls': 0, 'gpu_calls': 0, 'new_training_admissions': 0,
        'collection_launchable': False, 'owner_gpu_hold': 'Active', 'source_hashes': hashes,
    }
    with (BASE / 'teacher-ledger-check-20261013.json').open('x', encoding='utf-8') as output:
        json.dump(result, output, indent=2, sort_keys=True)
        output.write('\n')
    print(json.dumps({key: result[key] for key in (
        'state', 'final_distinct_tests_passed', 'prior_workspace_bindings_reverified',
        'prior_installed_bindings_reverified', 'collection_launchable')},
        indent=2))


if __name__ == '__main__':
    main()
