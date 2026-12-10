"""Prepare the owner-authorized body-locator experiment, without inference."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
BASE = ROOT / 'submissions/ext-budgetaware-v2'
CAND = ROOT / 'submissions/v2-locator-activation-20261022'
TASKS = ['click_2397', 'werkzeug_2692', 'cfn-lint_3947', 'cfn-lint_4023']

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def save(p, value):
    with Path(p).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, default=str)

def members(p):
    return {str(f.relative_to(p)).replace('\\', '/'): sha(f)
            for f in sorted(p.rglob('*')) if f.is_file() and '__pycache__' not in f.parts}

def eligibility():
    sys.path.insert(0, str(ROOT / 'dev/lora'))
    from heldout_exclusions import is_heldout
    from extract_trajectories import reserved_tasks
    prior = json.loads((ROOT/'eval/execution-20261022/training-audit-eligibility.json').read_text())
    sources = [{**s, 'current_sha256': sha(ROOT/s['path'])} for s in prior['sources']]
    assert all(s['sha256'] == s['current_sha256'] for s in sources), 'Exclusion ledger changed'
    roster = json.loads((ROOT/'eval/dev-loop/20261014-morning/lora-inputs/manifest.json').read_text())['roster']
    forbidden = set(reserved_tasks())
    for p in ['experiments/process-v1/policy.json', 'experiments/b00-localization-audit/manifest.json']:
        forbidden.update(json.loads((ROOT/p).read_text())['excluded_task_ids'])
    consumed = set(json.loads((ROOT/'eval/onpolicy-20261013/prepared-2150/training-consumption.json').read_text())['instance_ids'])
    rows = []
    for iid in TASKS:
        row = next(r for r in roster if r['instance_id'] == iid)
        assert iid in consumed and iid not in forbidden and not is_heldout(row), iid
        rows.append({'task': iid, 'repo': row['repo'], 'eligible': True, 'already_exposed': True})
    save(OUT/'eligibility.json', {'at_utc': datetime.now(timezone.utc).isoformat(), 'rows': rows, 'sources': sources})
