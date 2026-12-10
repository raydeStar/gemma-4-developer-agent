"""Preserve the setup failure and the separately reviewable replacement plan."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

out = Path(__file__).resolve().parent
root = out.parents[1]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
plan = json.loads((out / 'colab-plan-v3.json').read_text())
receipt = {
    'recorded_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'INFRASTRUCTURE_ERROR', 'scheduled_tasks': 54, 'scheduled_arms': 2,
    'task_rows': 0, 'model_server_started': False,
    'failure': 'Kaggle single-file fallback flattened subdirectories; requirements.lock was absent at its expected path.',
    'evidence': {str(p.relative_to(root)): sha(p) for p in (out / 'colab-return').iterdir() if p.is_file()},
    'runtime_packages_and_parser_identity': 'PASS before environment setup failure',
    'gate_a': 'UNVERIFIED: no inference ran', 'gate_b': 'INCOMPLETE: no paired results',
    'runtime_deleted': True, 'verification': 'Colab UI: 0 active sessions, 0 CU/hour, not connected',
    'starting_cu': 890.92, 'ending_cu': 890.22, 'observed_cu_spend': 0.70,
    'auto_retry': False,
    'replacement': {
        'state': 'PREPARED_NOT_LAUNCHED_AWAITING_OWNER',
        'label': plan['label'], 'launch_sha256': plan['launch_sha256'],
        'candidate_changed': False, 'tasks_changed': False, 'scoring_changed': False,
        'change': 'Preserve download subdirectories; check listing, lengths, and required filenames before model download.',
        'cpu_tests': '19 passed; synthetic 74-file observed layout included',
        'static_checks': 'PASS for four nested cells, watchdog, single evidence upload, and config identity',
        'cost': 'At observed 5.3 CU/hour, 150min plus 10min allocation reserve <=14.14 CU; prior 0.70 CU retained in the 20-CU total.',
        'admission': 'One fresh attempt only after owner approval and live rate <=7.2 CU/hour; all original gates unchanged.'
    }
}
(out / 'colab-attempt1-closeout.json').write_text(json.dumps(receipt, indent=2) + '\n')
status = root / 'STATUS.md'
text = status.read_text(encoding='utf-8')
entry = ('**2026-10-13 08:20 MDT (Codex): A Colab setup failed before inference: fallback downloads flattened environment paths; 0/108 rows, ~0.70 units, runtime deleted. Downloader repaired and 19 CPU tests pass; one replacement prepared, owner decision pending. Local calibration continues.**\n')
text = text.replace('## Lanes\n', '## Lanes\n\n' + entry, 1)
for line in text.splitlines():
    if line.startswith('**2026-10-13 07:48 MDT') or line.startswith('**2026-10-13 08:00 MDT'):
        if not line.endswith('**'):
            text = text.replace(line, line + '**', 1)
status.write_text(text, encoding='utf-8')
print(json.dumps({'receipt': 'eval/day-20261013/colab-attempt1-closeout.json', 'replacement_launch_sha256': plan['launch_sha256']}))
