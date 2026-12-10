"""Read out a screen or full54 bench: per-bundle results, paired wins/losses vs a baseline, exact sign test.

Usage: python eval/dev-loop/screen_report.py <evidence_dir | summary.json> [--baseline NAME] [--json]
       python eval/dev-loop/screen_report.py --fetch <label | gemma-bench-xxxx | owner/slug> [--fetch-dir DIR]

Finds the top-level summary.json (working/<phase>/summary.json). Group summaries (working/<phase>/groups/*/summary.json)
only add rows the top level does not have yet, so a mid-run snapshot reads as a partial result (attempted < expected).
--fetch downloads snapshot.zip from the latest version of the run's private evidence dataset
(raydestar/gemma-bench-<sha256(label)[:10]>, written every 20 min by the staged launch.py) and reports on it.
Row flags:
  INFRA   exception or skipped row: excluded from counts and pairing.
  SUSPECT test exit code 2/4 or a collection/conftest error: kept as unresolved (often the agent broke the
          import) but listed, because launch.py treats them as bad rows.
Latency check: per-task vLLM windows give mean concurrent streams and per-call latency; compared with the
time_scale calibration run (A100-40GB, N=2) this yields the hosted-equivalent time_scale actually delivered.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from math import comb
from pathlib import Path, PurePosixPath
import re
import shutil
import statistics
import subprocess
import tempfile
import zipfile

FLAGGED = {'marshmallow_1524': 'gold-patch exposure incident 2026-10-16'}
COLLECTION = ('ConftestImportFailure', 'ImportError while loading conftest', 'ERROR collecting')
# Calibration reference: ext-budgetaware-v2 vs v2-fast6, A100-40GB, N=2, time_scale 0.61 (per-task windows).
REFERENCE = {'itl_ms': 25.4, 'prefill_s': 0.63, 'tokens_per_call': 311, 'time_scale': 0.61}


def find_summary(path):
    path = Path(path)
    if path.is_file():
        return path
    hits = sorted(p for p in path.rglob('summary.json') if 'groups' not in p.parts and 'agents' not in p.parts)
    if not hits:
        raise SystemExit(f'No summary.json under {path}')
    if len(hits) > 1:
        raise SystemExit(f'Several summaries, pass one: {[str(h) for h in hits]}')
    return hits[0]


def evidence_slug(label, owner='raydestar'):
    """Per-run private evidence dataset for a launch label (prepare_screen.py and launch.py agree on this)."""
    return f'{owner}/gemma-bench-' + hashlib.sha256(label.encode()).hexdigest()[:10]


def resolve_slug(name, owner='raydestar'):
    if '/' in name:
        return name
    if re.fullmatch(r'gemma-bench-[0-9a-f]{10}', name):
        return f'{owner}/{name}'
    return evidence_slug(name, owner)


def safe_extract(archive, dest):
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            rel = PurePosixPath(info.filename)
            if rel.is_absolute() or '..' in rel.parts or chr(92) in info.filename or ':' in info.filename:
                raise SystemExit(f'Unsafe path in {archive}: {info.filename}')
        z.extractall(dest)


def fetch(name, dest=None, kaggle=None):
    """Download snapshot.zip from the latest version of the run's evidence dataset; return the extracted dir."""
    slug = resolve_slug(name)
    dest = Path(dest or tempfile.mkdtemp(prefix=slug.split('/')[1] + '-'))
    raw = dest / 'download'
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir(parents=True)
    exe = kaggle or shutil.which('kaggle') or 'kaggle'
    r = subprocess.run([exe, 'datasets', 'download', slug, '-f', 'snapshot.zip', '-p', str(raw), '-q'],
                       capture_output=True, text=True)
    hits = sorted(raw.glob('snapshot*.zip'))
    if r.returncode or not hits or '404' in r.stdout + r.stderr:
        raise SystemExit(f'Fetch of {slug} failed (rc {r.returncode}): {(r.stdout + r.stderr)[-500:]}')
    archive = hits[0]
    with zipfile.ZipFile(archive) as z:  # Kaggle may wrap a single-file download in another zip
        names = z.namelist()
    if names == ['snapshot.zip']:
        safe_extract(archive, raw / 'inner')
        archive = raw / 'inner/snapshot.zip'
    out = dest / 'snapshot'
    if out.exists():
        shutil.rmtree(out)
    safe_extract(archive, out)
    print(f'fetched {slug} -> {out}', flush=True)
    info = out / 'snapshot-info.json'
    if info.is_file():
        meta = json.loads(info.read_text(encoding='utf-8'))
        print(f"snapshot {meta.get('tag')} final={meta.get('final')} at t+{meta.get('elapsed_min')} min", flush=True)
    return out


def load_evidence(path):
    """Summary for a summary.json or an evidence dir, plus rows from group summaries the top level lacks."""
    path = Path(path)
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8')), path
    tops = sorted(p for p in path.rglob('summary.json') if 'groups' not in p.parts and 'agents' not in p.parts)
    groups = sorted(p for p in path.rglob('summary.json') if 'groups' in p.parts and 'agents' not in p.parts)
    if len(tops) > 1:
        raise SystemExit(f'Several summaries, pass one: {[str(h) for h in tops]}')
    if not tops and not groups:
        raise SystemExit(f'No summary.json under {path}')
    summary = json.loads(tops[0].read_text(encoding='utf-8')) if tops else {'runs': []}
    if not tops:  # first group still running: use the phase config the launcher wrote
        configs = sorted(path.glob('*-config.json'))
        summary['config'] = json.loads(configs[0].read_text(encoding='utf-8')) if len(configs) == 1 else {}
    seen = {(r['task'], r['bundle']) for r in summary['runs']}
    added = 0
    for g in groups:
        try:
            part = json.loads(g.read_text(encoding='utf-8'))
        except ValueError:
            continue
        if not summary.get('env'):
            summary['env'] = part.get('env') or {}
        for row in part.get('runs', []):
            if (row['task'], row['bundle']) not in seen:
                seen.add((row['task'], row['bundle']))
                summary['runs'].append(row)
                added += 1
    summary['partial_rows_from_groups'] = added
    return summary, tops[0] if tops else path


def classify(row):
    if row.get('exception') or row.get('skipped'):
        return 'INFRA'
    if row.get('test_exit_code') in (2, 4) or any(s in (row.get('test_output_tail') or '') for s in COLLECTION):
        return 'SUSPECT'
    return ''


def sign_test(wins, losses):
    """Exact two-sided binomial sign test on discordant pairs (ties dropped)."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(wins, losses) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def latency(runs, time_scale):
    by_task = defaultdict(list)
    for r in runs:
        by_task[r['task']].append(r)
    conc, itl, pre = [], [], []
    for rows in by_task.values():
        delta = rows[0].get('vllm_delta') or {}
        wall = max((r.get('wall_seconds') or 0) for r in rows)
        if not wall or not delta.get('vllm:inter_token_latency_seconds_count'):
            continue
        conc.append(delta.get('vllm:e2e_request_latency_seconds_sum', 0) / wall)
        itl.append(1000 * delta['vllm:inter_token_latency_seconds_sum'] / delta['vllm:inter_token_latency_seconds_count'])
        if delta.get('vllm:request_prefill_time_seconds_count'):
            pre.append(delta['vllm:request_prefill_time_seconds_sum'] / delta['vllm:request_prefill_time_seconds_count'])
    if not itl:
        return None
    ref = REFERENCE
    per_call = lambda i, p: p + ref['tokens_per_call'] * i / 1000
    measured = per_call(statistics.mean(itl), statistics.mean(pre) if pre else ref['prefill_s'])
    ratio = measured / per_call(ref['itl_ms'], ref['prefill_s'])
    return {'windows': len(itl), 'mean_streams': round(statistics.mean(conc), 2), 'itl_ms': round(statistics.mean(itl), 1),
            'prefill_s': round(statistics.mean(pre), 2) if pre else None, 'per_call_vs_ref': round(ratio, 3),
            'hosted_equivalent_time_scale': round(time_scale / ratio, 3) if time_scale else None}


def report(summary, baseline=None):
    cfg = summary.get('config', {})
    bundles = list(cfg.get('bundles') or dict.fromkeys(r['bundle'] for r in summary['runs']))
    baseline = baseline or bundles[0]
    if baseline not in bundles:
        raise SystemExit(f'Baseline {baseline} not in {bundles}')
    cells, flags = {}, []
    for r in summary['runs']:
        flag = classify(r)
        cells[(r['task'], r['bundle'])] = (r, flag)
        if flag or r['task'] in FLAGGED:
            detail = r.get('exception') or r.get('skipped') or (f"exit {r.get('test_exit_code')}" if flag else '')
            if r['task'] in FLAGGED:
                detail = '; '.join(filter(None, [detail, 'flagged: ' + FLAGGED[r['task']]]))
            flags.append({'task': r['task'], 'bundle': r['bundle'], 'flag': flag or 'FLAGGED-TASK',
                          'detail': str(detail)[:160]})
    tasks = list(dict.fromkeys(cfg.get('tasks') or [r['task'] for r in summary['runs']]))
    per_bundle = {}
    for b in bundles:
        rows = [cells[(t, b)][0] for t in tasks if (t, b) in cells and cells[(t, b)][1] != 'INFRA']
        walls = [r.get('wall_seconds') or 0 for r in rows]
        calls = [r['total_llm_calls'] for r in rows if r.get('total_llm_calls') is not None]
        per_bundle[b] = {'solved': sum(r.get('resolved') is True for r in rows), 'attempted': len(rows),
                         'expected': len(tasks),
                         'infra': sum(1 for t in tasks if (t, b) not in cells or cells[(t, b)][1] == 'INFRA'),
                         'timeouts': sum('timeout' in str(r.get('error_message') or '').lower() for r in rows),
                         'mean_min': round(statistics.mean(walls) / 60, 2) if walls else None,
                         'mean_calls': round(statistics.mean(calls), 1) if calls else None}
    paired = {}
    for b in bundles:
        if b == baseline:
            continue
        wins, losses, ties, win_tasks, loss_tasks = 0, 0, 0, [], []
        for t in tasks:
            x, y = cells.get((t, b)), cells.get((t, baseline))
            if not x or not y or 'INFRA' in (x[1], y[1]):
                continue
            a, c = x[0].get('resolved') is True, y[0].get('resolved') is True
            if a and not c:
                wins += 1
                win_tasks.append(t)
            elif c and not a:
                losses += 1
                loss_tasks.append(t)
            else:
                ties += 1
        paired[b] = {'wins': wins, 'losses': losses, 'ties': ties, 'net': wins - losses,
                     'sign_test_p': round(sign_test(wins, losses), 4), 'win_tasks': win_tasks, 'loss_tasks': loss_tasks}
    return {'baseline': baseline, 'tasks': len(tasks), 'arms': len(bundles), 'time_scale': cfg.get('time_scale'),
            'rows': len(summary['runs']), 'expected_rows': len(tasks) * len(bundles),
            'time_scale_gpu': cfg.get('time_scale_gpu'), 'gpu': (summary.get('env') or {}).get('gpus', '').split('\n')[0],
            'per_bundle': per_bundle, 'paired_vs_baseline': paired, 'flags': flags,
            'latency': latency(summary['runs'], cfg.get('time_scale'))}


def render(out):
    partial = (f"PARTIAL: {out['rows']}/{out['expected_rows']} rows returned\n"
               if out.get('rows', 0) < out.get('expected_rows', 0) else '')
    lines = [partial + f"{out['tasks']} tasks x {out['arms']} arms, time_scale {out['time_scale']} ({out['time_scale_gpu'] or 'single'}), "
             f"GPU {out['gpu'] or '?'}; baseline {out['baseline']}", '',
             f"{'bundle':28s} {'solved':>9s} {'infra':>5s} {'t/o':>4s} {'min/task':>8s} {'calls':>6s}"]
    for b, s in out['per_bundle'].items():
        lines.append(f"{b:28s} {s['solved']:>3d}/{s['attempted']:<5d} {s['infra']:>5d} {s['timeouts']:>4d} "
                     f"{s['mean_min'] if s['mean_min'] is not None else '-':>8} {s['mean_calls'] if s['mean_calls'] is not None else '-':>6}")
    lines.append('')
    for b, p in out['paired_vs_baseline'].items():
        lines.append(f"{b} vs {out['baseline']}: {p['wins']}W/{p['losses']}L/{p['ties']}T net {p['net']:+d}, "
                     f"sign test p={p['sign_test_p']}  wins {p['win_tasks']} losses {p['loss_tasks']}")
    if out['latency']:
        lines += ['', f"latency: {out['latency']}"]
    if out['flags']:
        lines += ['', 'flags:'] + [f"  {f['flag']:12s} {f['task']} [{f['bundle']}] {f['detail']}" for f in out['flags']]
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('evidence', nargs='?')
    ap.add_argument('--baseline')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--fetch', metavar='LABEL_OR_SLUG', help='download the latest snapshot of a run first')
    ap.add_argument('--fetch-dir', help='where to put the download (default: a new temp dir)')
    a = ap.parse_args(argv)
    if bool(a.fetch) == bool(a.evidence):
        ap.error('pass an evidence path or --fetch (exactly one)')
    summary, path = load_evidence(fetch(a.fetch, a.fetch_dir) if a.fetch else a.evidence)
    out = report(summary, a.baseline)
    out['summary_path'] = str(path)
    print(json.dumps(out, indent=1) if a.json else render(out))


if __name__ == '__main__':
    main()
