"""Shared receipts and paired statistics for the local proxy tier."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import math
import random
import re
from pathlib import Path

LABEL = 'TIER1-PROXY'
ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
BURNED = ['marshmallow-code__marshmallow-1343', 'pydicom__pydicom-1256',
          'pydicom__pydicom-1694', 'pylint-dev__astroid-1196']


def solver_termination(error):
    """Normal harness budgets still yield gradeable patches; the butler keeps receipts."""
    if not error:
        return 'COMPLETED'
    patterns = {
        'TIME_BUDGET': r'Agent exceeded session timeout \([0-9]+(?:\.[0-9]+)? min\)',
        'TOOL_BUDGET': r'Agent exceeded tool call budget \([0-9]+ calls\)',
        'TURN_BUDGET': r'Agent exceeded turns budget \([0-9]+ turns\)',
    }
    for classification, pattern in patterns.items():
        if re.fullmatch(pattern, error):
            return classification
    if error == 'Agent exceeded maximum allowed LLM turns':
        return 'TURN_BUDGET'
    if error == 'Agent completed execution without calling submit_patch.':
        return 'NO_EXPLICIT_SUBMISSION'
    return 'PLUMBING_ERROR'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    temp.replace(path)


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def linux_path(path):
    s = str(path).replace('\\', '/')
    return '/mnt/' + s[0].lower() + s[2:] if len(s) > 2 and s[1] == ':' else s


def mcnemar(baseline_only, variant_only):
    """Two-sided exact conditional binomial test; ties carry no evidence."""
    n = baseline_only + variant_only
    return min(1.0, 2 * sum(math.comb(n, k) for k in
                           range(min(baseline_only, variant_only) + 1)) / 2**n) if n else 1.0


def paired(baseline, variant):
    """Pair by task AND seed; bootstrap whole tasks to preserve seed dependence."""
    def index(rows):
        result = {}
        for row in rows:
            key = (row['instance_id'], row['seed'])
            if key in result:
                raise ValueError('DUPLICATE_TASK_SEED')
            result[key] = row
        return result
    b, v = index(baseline), index(variant)
    rows, missing, by_task = [], [], {}
    for key in sorted(set(b) | set(v)):
        if key not in b or key not in v or any(x[key]['status'] not in ['PASS', 'FAIL'] for x in (b, v)):
            missing.append({'instance_id': key[0], 'seed': key[1], 'status': 'UNPAIRED_OR_INFRASTRUCTURE'})
            continue
        delta = int(v[key]['resolved']) - int(b[key]['resolved'])
        by_task.setdefault(key[0], []).append(delta)
        rows.append({'instance_id': key[0], 'seed': key[1], 'B00': b[key]['resolved'],
                     'variant': v[key]['resolved'], 'delta': delta})
    bo = sum(r['delta'] == -1 for r in rows)
    vo = sum(r['delta'] == 1 for r in rows)
    delta = sum(r['delta'] for r in rows) / len(rows) if rows else None
    ci = None
    if rows:
        rng = random.Random(4096)
        clusters = list(by_task.values())
        draws = []
        for _ in range(10000):
            sample = [rng.choice(clusters) for _ in clusters]
            draws.append(sum(sum(c) for c in sample) / sum(map(len, sample)))
        draws.sort()
        ci = [draws[249], draws[9749]]
    return {'label': LABEL, 'pairs': rows, 'unpaired': missing, 'complete_pairs': len(rows),
            'baseline_resolved': sum(r['B00'] for r in rows),
            'variant_resolved': sum(r['variant'] for r in rows),
            'baseline_only': bo, 'variant_only': vo, 'discordant_pairs': bo + vo,
            'paired_delta': delta, 'paired_delta_CI95': ci,
            'CI_method': '10000 paired task-cluster bootstrap resamples; seed 4096',
            'exact_McNemar_p': mcnemar(bo, vo),
            'p_scope': 'Episode pairs; repeated seeds within a task are dependent. Descriptive screening, not promotion.'}


def tags(rows, seeds):
    grouped = {}
    for row in rows:
        grouped.setdefault(row['instance_id'], []).append(row)
    result = {}
    for tid, values in grouped.items():
        valid = len(values) == len(seeds) and {r['seed'] for r in values} == set(seeds)
        valid = valid and all(r['status'] in ['PASS', 'FAIL'] for r in values)
        solved = sum(bool(r.get('resolved')) for r in values)
        result[tid] = 'UNKNOWN' if not valid else 'ALWAYS' if solved == len(seeds) else 'NEVER' if not solved else 'SOMETIMES'
    return result


def guardrails(rows):
    calls = sum(r.get('tool_calls', 0) for r in rows)
    invalid = sum(r.get('invalid_calls', 0) for r in rows)
    return {'episodes': len(rows), 'invalid_calls': invalid, 'tool_calls': calls,
            'invalid_call_rate': invalid / calls if calls else None,
            'turns_used': sum(r.get('turns', 0) for r in rows),
            'submitted_patches': sum(r.get('patch_kind') == 'SUBMITTED' for r in rows),
            'recovered_patches': sum(r.get('patch_kind') == 'RECOVERED' for r in rows),
            'episode_wall_seconds': sum(r.get('wall_seconds', 0) for r in rows),
            'infrastructure_errors': sum(r['status'] not in ['PASS', 'FAIL'] for r in rows)}


def trace_metrics(trace):
    """Read the pinned ATIF trace format without mistaking text for event records."""
    calls, observations = [], []
    for step in trace.get('steps', []):
        calls.extend(step.get('tool_calls', []))
        observation = step.get('observation') or {}
        content = observation.get('content')
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except json.JSONDecodeError:
                content = {'error_message': content}
        observations.append({'tool_name': observation.get('extra', {}).get('tool_name'), 'content': content})
    required = {'run_command': ['command'], 'read_file': ['filepath'],
                'write_file': ['filepath', 'content'], 'edit_file': ['filepath', 'old_string', 'new_string'],
                'get_status': [], 'submit_patch': []}
    invalid = 0
    for c in calls:
        name, args = c.get('function_name'), c.get('arguments')
        invalid += name not in required or not isinstance(args, dict) or any(k not in (args or {}) for k in required.get(name, []))
    submitted = any(o['tool_name'] == 'submit_patch' and isinstance(o['content'], dict)
                    and o['content'].get('status') == 'ok' for o in observations)
    return {'tool_calls': len(calls), 'invalid_calls': invalid,
            'turns': sum(s.get('source') == 'agent' for s in trace.get('steps', [])),
            'submitted': submitted}


CALIBRATION_FIELDS = ['variant', 'date', 'tier1_resolved_rate', 'B00_resolved_rate',
                      'paired_delta', 'paired_delta_CI95', 'kaggle_submission_id',
                      'hosted_score', 'hosted_delta_vs_B00', 'batch_id']


def calibration(path, entry=None):
    """Append only from an explicit submission receipt; this module cannot submit."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open('x', newline='', encoding='utf-8') as f:
            csv.DictWriter(f, fieldnames=CALIBRATION_FIELDS).writeheader()
    if entry is None:
        return
    if set(entry) != set(CALIBRATION_FIELDS) or not entry['kaggle_submission_id']:
        raise ValueError('CALIBRATION_REQUIRES_COMPLETE_SUBMISSION_RECEIPT')
    with path.open(newline='', encoding='utf-8') as f:
        prior = list(csv.DictReader(f))
    if any(r['kaggle_submission_id'] == str(entry['kaggle_submission_id']) for r in prior):
        raise ValueError('SUBMISSION_ALREADY_LOGGED')
    with path.open('a', newline='', encoding='utf-8') as f:
        csv.DictWriter(f, fieldnames=CALIBRATION_FIELDS).writerow(entry)
