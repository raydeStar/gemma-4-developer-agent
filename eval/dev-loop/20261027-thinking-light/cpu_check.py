"""CPU check for the thinking-light pair: v2-k1024 against v2, v2-c32-7m-k1024 against v2-c32-7m.

Real harness (swegemma / ADK) with the scripted fake model of eval/dev-loop/20261024-c32/cpu_check.py: 34 cheap
run_command calls (echo), then a final text. Expected per pair: call budget, refusal and budget_warning points equal
to the parent (v2 28/29/18, c32-7m 32/33/22). The m2 proxy forwards only its KEEP fields to the fake, so the raw
request body the harness sends (what vLLM gets on the scorer) is recorded at proxy ingress, before cleaning: the
candidate must carry thinking budget 1024, the control 4096, and every other request parameter must match.
Also: bundle byte-identity outside sampling.yaml and SOURCE.md, the packaged archive matches the bundle, parser safety.
No inference, no Docker (subprocess sandbox). Run in WSL with a task env python.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import zipfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop/20261024-c32'))
import cpu_check as c32_check  # noqa: E402  (reuses its fake model, call table and m2_driver episode runner)
import par_proxy  # noqa: E402  (on sys.path via m2_driver)

m2_driver = c32_check.m2_driver
PAIRS = [  # control, candidate, package, expected (executed, first refused, first warning)
    ('ext-budgetaware-v2', 'v2-k1024', 'v2-k1024-20261026', (28, 29, 18)),
    ('v2-c32-7m', 'v2-c32-7m-k1024', 'v2-c32-7m-k1024-20261026', (32, 33, 22)),
]
SEEN = []
_clean = par_proxy.clean_request


def recording_clean(body):
    SEEN.append({k: v for k, v in body.items() if k not in ('messages', 'tools')})
    return _clean(body)


par_proxy.clean_request = recording_clean


def sha(data):
    return hashlib.sha256(data).hexdigest()


def budget_fields(obj, path=''):
    """Every (dotted path, value) in a request body whose key names a thinking setting or budget."""
    hits = []
    for k, v in (obj.items() if isinstance(obj, dict) else []):
        p = f'{path}.{k}' if path else k
        if isinstance(v, dict):
            hits += budget_fields(v, p)
        elif 'thinking' in k or 'budget' in k:
            hits.append((p, v))
    return hits


def bundle_checks(base, cand, package):
    files = lambda b: {p.relative_to(b).as_posix() for p in b.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    identical = {f: sha((base / f).read_bytes()) == sha((cand / f).read_bytes())
                 for f in ['agent.yaml', 'eval_config.yaml', 'prompts/system.md']}
    old, new = ((d / 'configs/sampling.yaml').read_text().splitlines() for d in (base, cand))
    source, parent_source = (cand / 'SOURCE.md').read_bytes(), (base / 'SOURCE.md').read_bytes()
    meta = json.loads((package / 'package.json').read_text())
    with zipfile.ZipFile(package / 'submission.zip') as zipped:
        zipped_members = {n: sha(zipped.read(n)) for n in zipped.namelist()}
    bundle_members = {f: sha((cand / f).read_bytes()) for f in sorted(files(cand))}
    return {'identical': identical, 'same_file_set': files(base) == files(cand),
            'sampling_added': [l for l in new if l not in old], 'sampling_removed': [l for l in old if l not in new],
            'source_md_parent_suffix': source.endswith(parent_source), 'source_md_lf_only': b'\r' not in source,
            'archive_sha256': meta['archive_sha256'],
            'archive_matches': zipped_members == bundle_members == meta['members']
                               and sha((package / 'submission.zip').read_bytes()) == meta['archive_sha256']}


def main():
    work = HERE / time.strftime('cpu-check-%Y%m%dT%H%M%S')
    work.mkdir()
    m2_driver.OUT = work
    report, all_ok = {}, True
    for base_name, cand_name, pkg, (calls, refuse, warn) in PAIRS:
        base, cand = ROOT / 'submissions' / base_name, ROOT / 'submissions' / cand_name
        bundle = bundle_checks(base, cand, ROOT / 'eval/packages' / pkg)
        result = {}
        for name, path in ((base_name, base), (cand_name, cand)):
            fake = c32_check.Fake()
            SEEN.clear()
            row = m2_driver.episode(name, 'synthetic', str(path), 'click_2397', fake.url, 'k', time.time() + 900)
            fake.server.shutdown()
            table = c32_check.call_table(work / name / 'episode/trace.json')
            requests = list(SEEN)
            fields = sorted({(p, json.dumps(v)) for r in requests for p, v in budget_fields(r)})
            budgets = sorted({v for r in requests for p, v in budget_fields(r) if p.endswith('budget')}, key=str)
            result[name] = {'state': row['state'], 'agent_error': row['agent_error'], 'calls_seen': len(table),
                            'executed': sum(r['executed'] for r in table),
                            'first_warning_call': c32_check.first(table, 'warning'),
                            'first_refused_call': c32_check.first(table, 'refused'),
                            'requests': len(requests), 'thinking_fields': [list(f) for f in fields],
                            'thinking_budget_values': budgets,
                            'requests_with_budget': sum(any(p.endswith('budget') for p, _ in budget_fields(r)) for r in requests),
                            'other_params': sorted({json.dumps({k: v for k, v in r.items() if not budget_fields({k: v})},
                                                               sort_keys=True) for r in requests})}
            print(name, json.dumps({k: v for k, v in result[name].items() if k != 'other_params'}), flush=True)
        parser = subprocess.run([sys.executable, str(ROOT / 'dev/check_parser_safety.py'), str(cand)],
                                capture_output=True, text=True).stdout.strip()
        c, k = result[base_name], result[cand_name]
        checks = {
            'only thinking_budget differs (agent, eval_config, prompt byte-identical; SOURCE.md = header + parent, LF)':
                all(bundle['identical'].values()) and bundle['same_file_set']
                and bundle['sampling_added'] == ['  thinking_budget: 1024'] and bundle['sampling_removed'] == ['  thinking_budget: 4096']
                and bundle['source_md_parent_suffix'] and bundle['source_md_lf_only'],
            'packaged archive == bundle files == package.json': bundle['archive_matches'],
            'parser-safe': 'parser-safe' in parser,
            f'calls {calls}, refusal {refuse}, warning {warn} in both (unchanged from parent)':
                all((x['executed'], x['first_refused_call'], x['first_warning_call']) == (calls, refuse, warn) for x in (c, k)),
            'every request carries thinking budget 1024 (control 4096)':
                k['thinking_budget_values'] == [1024] and k['requests_with_budget'] == k['requests'] > 0
                and c['thinking_budget_values'] == [4096] and c['requests_with_budget'] == c['requests'] > 0,
            'all other request parameters identical to control': c['other_params'] == k['other_params'],
        }
        for name, ok in checks.items():
            print(('PASS ' if ok else 'FAIL ') + name, flush=True)
        all_ok &= all(checks.values())
        report[cand_name] = {'control': base_name, 'bundle': bundle, 'parser': parser, 'result': result, 'checks': checks}
    (work / 'cpu-check.json').write_text(json.dumps(report, indent=2))
    print('ALL PASS' if all_ok else 'SOME CHECKS FAILED', flush=True)


if __name__ == '__main__':
    main()
