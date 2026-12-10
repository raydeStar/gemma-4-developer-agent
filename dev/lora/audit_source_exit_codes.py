"""Trace admitted public command observations back to eligible source trajectories.

Only selected, currently eligible task/run IDs permit source-body parsing. Other
source rows are streamed for hashing and header metadata only. No model calls.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from audit_v9_admission import ROOT, digest, key, rows
from audit_sft_recovery import as_dict, events
from convert_openhands import Converter, FOOTER, repo_root
from heldout_exclusions import is_heldout
from sanitize_sft import rewrite_text
from source_intake import source_header

CORE = ('status', 'exit_code', 'stdout', 'stderr')


def signature(command, observation):
    return json.dumps([command, {k: observation.get(k) for k in CORE}], sort_keys=True, ensure_ascii=False)


def classify_match(matches):
    if not matches:
        return 'unmatched_source_command'
    states = set(matches)
    if len(states) != 1:
        return 'ambiguous_source_provenance'
    return next(iter(states))


def source_commands(row, renamed):
    tr = row['trajectory']
    c = Converter.__new__(Converter)
    c.require_exit_codes = False  # Reconstruct archived v9 conversions; never admit new training data here.
    c.root = repo_root(tr[1].get('content') or '', tr)
    result = defaultdict(list)
    for i, message in enumerate(tr):
        if message.get('role') != 'assistant':
            continue
        observations = {}
        j = i + 1
        while j < len(tr) and tr[j].get('role') == 'tool':
            oid = tr[j].get('tool_call_id')
            if oid in observations:
                raise ValueError('duplicate source tool reply')
            observations[oid] = tr[j].get('content') or ''
            j += 1
        for call in message.get('tool_calls') or []:
            f = call.get('function') or {}
            if f.get('name') != 'execute_bash':
                continue
            args = as_dict(f.get('arguments'))
            if args is None or not isinstance(args.get('command'), str):
                raise ValueError('invalid source command arguments')
            present = call.get('id') in observations
            observation = observations.get(call.get('id'), '')
            if not isinstance(observation, str):
                raise ValueError('unsupported source observation type')
            converted = c.tool_result('execute_bash', args, observation)
            converted = json.loads(rewrite_text(json.dumps(converted, ensure_ascii=False), renamed))
            command = rewrite_text(c.fix_cmd(args['command']), renamed)
            state = ('missing_source_tool_reply' if not present else
                     'explicit_recognized_exit_footer' if FOOTER.search(observation) else
                     'missing_recognized_exit_footer')
            result[signature(command, converted)].append(state)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit('refusing to overwrite source-provenance evidence')
    selected = ROOT / 'eval/lora/sft_v8b_train.jsonl'
    rendered = ROOT / 'eval/lora/rendered_sft_v9_train.jsonl'
    previous = ROOT / 'eval/handoff-20261012/v9-training-admission-audit-20261012.json'
    old = json.loads(previous.read_text())
    for path in (selected, rendered):
        entry = next(e for e in old['inputs'] if e['path'] == path.relative_to(ROOT).as_posix())
        if digest(path) != entry['sha256']:
            raise ValueError('input drift since admission audit')
    cap = old['training_log']['args']['max_len']
    lengths = {key(r): r['n_tokens'] for r in rows(rendered)}
    policy_path = ROOT / 'experiments/process-v1/policy.json'
    split_path = ROOT / 'official/competition/experiment-split-v1.json'
    banned = set(json.loads(policy_path.read_text())['excluded_task_ids'])
    split = json.loads(split_path.read_text())['splits']
    for name in ('confirmation', 'singleton_sentinel'):
        banned.update(t if isinstance(t, str) else t['instance_id'] for t in split[name])
    allowed = {}
    for example in rows(selected):
        if (example['task'] in banned or is_heldout(example)
                or lengths.get(key(example), cap + 1) > cap
                or example.get('source') not in ('scale', 'oswe')):
            continue
        if key(example) in allowed:
            raise ValueError('duplicate admitted identity')
        converted, ambiguous = events(example['messages'])
        if ambiguous:
            raise ValueError('ambiguous admitted tool turn')
        allowed[key(example)] = {'source': example['source'], 'renamed': example.get('sanitized', {}).get('renamed') or {},
                                 'commands': [e for e in converted if e['name'] == 'run_command']}
    found, totals, details, source_files = set(), defaultdict(Counter), [], []
    for source in ('scale', 'oswe'):
        path = ROOT / f'eval/lora/{source}_stage1.jsonl'
        before = path.stat()
        h, scanned, admitted_source_rows = hashlib.sha256(), 0, 0
        with path.open('rb') as stream:
            for line in stream:
                h.update(line)
                if not line.strip():
                    continue
                scanned += 1
                header = source_header(line)
                k = (header['instance_id'], source + ':' + str(header['trajectory_id']))
                if k not in allowed:
                    continue
                if header['instance_id'] in banned or is_heldout(header):
                    raise ValueError('selected source header is now reserved; no body inspection')
                if k in found:
                    raise ValueError('duplicate admitted source identity')
                found.add(k)
                admitted_source_rows += 1
                mapping = source_commands(json.loads(line), allowed[k]['renamed'])
                counter = Counter(examples=1)
                for e in allowed[k]['commands']:
                    if e['arguments'] is None or e['observation'] is None:
                        counter['unmatched_or_unstructured_admitted_call'] += 1
                        continue
                    sig = signature(e['arguments'].get('command'), e['observation'])
                    state = classify_match(mapping.get(sig))
                    counter[state] += 1
                    counter['admitted_run_command_calls'] += 1
                counter['examples_with_missing_footer_matched_call'] = int(counter['missing_recognized_exit_footer'] > 0)
                counter['examples_with_missing_source_reply'] = int(counter['missing_source_tool_reply'] > 0)
                totals[source].update(counter)
                details.append({'identity_sha256': hashlib.sha256(json.dumps(k).encode()).hexdigest(),
                                'source': source, 'counts': dict(counter)})
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError('source changed during audit')
        source_files.append({'path': path.relative_to(ROOT).as_posix(), 'sha256': h.hexdigest(),
                             'bytes': after.st_size, 'metadata_rows_streamed': scanned,
                             'eligible_source_bodies_inspected': admitted_source_rows})
    report = {
        'at_utc': datetime.now(timezone.utc).isoformat(), 'state': 'CPU_SOURCE_PROVENANCE_DIAGNOSTIC',
        'allowed_examples': len(allowed), 'found_source_examples': len(found),
        'source_examples_missing': len(set(allowed) - found), 'by_source': {k: dict(v) for k, v in totals.items()},
        'per_example_opaque': details, 'source_files': source_files,
        'caveats': ['Exact command and converted core-observation matching; unrelated source calls do not count.',
                    'Unknown provenance is never counted as known success or failure.',
                    'A missing recognized footer means uncertainty, not proof that the original command failed.',
                    'Duplicate matching source calls with different provenance remain ambiguous.',
                    'Directory-view conversions can produce run_command calls without an execute_bash source; these remain unmatched.',
                    'No source-body inspection outside currently eligible admitted public task/run IDs.',
                    'No training, inference, source modification or dataset upload.'],
        'inputs': [{'path': p.relative_to(ROOT).as_posix(), 'sha256': digest(p)} for p in
                   (selected, rendered, previous, policy_path, split_path, Path(__file__),
                    ROOT / 'dev/lora/convert_openhands.py', ROOT / 'dev/lora/sanitize_sft.py',
                    ROOT / 'dev/lora/audit_sft_recovery.py', ROOT / 'dev/lora/heldout_exclusions.py',
                    ROOT / 'dev/lora/source_intake.py')],
    }
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k: report[k] for k in ('state', 'allowed_examples', 'found_source_examples',
                                           'source_examples_missing', 'by_source')}))


if __name__ == '__main__':
    main()
