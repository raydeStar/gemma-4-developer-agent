"""CPU-only numeric reconciliation. Text payloads in mixed JSON are skipped.

The ledger admits timestamps; the private monologue stays behind the curtain.
"""
import ast
import collections
import datetime as dt
import hashlib
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
BASE = 'ext-budgetaware-v2'
CAND = 'v2-c32-7m'
STABLE = ['pvlib_1224', 'pvlib_1589', 'sqlfluff_2419', 'sqlfluff_2573', 'sqlfluff_4753']
LATE = ['marshmallow_1810', 'pvlib_1154', 'pvlib_1193', 'pydicom_965', 'sqlfluff_4834']
PANEL = ['pydicom_1000', 'marshmallow_1702', 'pvlib_1154', 'marshmallow_1810',
         'pydicom_1050', 'pvlib_1165', 'pvlib_1193', 'sqlfluff_2998', 'pydicom_800',
         'pvlib_1349', 'pvlib_1606', 'sqlfluff_4151', 'pvlib_1707', 'pydicom_965',
         'sqlfluff_4834'] + STABLE


def fingerprint(p):
    return {'path': p.relative_to(ROOT).as_posix(), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}


class Projection:
    """Parse JSON structure, decoding values only at explicitly selected paths.

    Opaque string payloads are scanned only to find their closing delimiter;
    message/content/arguments/patch/test fields never become Python values.
    """
    def __init__(self, text):
        self.text, self.i = text, 0
        self.skipped_strings = 0

    def ws(self):
        while self.i < len(self.text) and self.text[self.i].isspace():
            self.i += 1

    def string(self, selected):
        start = self.i
        assert self.text[self.i] == '"'
        self.i += 1
        while self.i < len(self.text):
            c = self.text[self.i]
            self.i += 1
            if c == '\\':
                self.i += 1
            elif c == '"':
                if selected == 'error_category':
                    prefix = self.text[start + 1:min(self.i - 1, start + 65)]
                    if prefix.startswith('Agent exceeded session timeout'):
                        return 'time_cap'
                    if 'tool call' in prefix.lower() or 'tool_call' in prefix.lower():
                        return 'call_cap'
                    return 'other' if prefix else None
                if selected:
                    return json.loads(self.text[start:self.i])
                self.skipped_strings += 1
                return None
        raise ValueError('Unterminated JSON string')

    def value(self, schema):
        self.ws()
        c = self.text[self.i]
        if c == '{':
            self.i += 1
            out = {}
            self.ws()
            while self.text[self.i] != '}':
                key = self.string(bool(schema))
                self.ws()
                assert self.text[self.i] == ':'
                self.i += 1
                selected = schema.get(key) if isinstance(schema, dict) else None
                value = self.value(selected)
                if selected is not None:
                    out[key] = value
                self.ws()
                if self.text[self.i] != ',':
                    break
                self.i += 1
                self.ws()
            assert self.text[self.i] == '}'
            self.i += 1
            return out if schema else None
        if c == '[':
            self.i += 1
            out = []
            self.ws()
            while self.text[self.i] != ']':
                v = self.value(schema[0] if isinstance(schema, list) else None)
                if schema:
                    out.append(v)
                self.ws()
                if self.text[self.i] != ',':
                    break
                self.i += 1
                self.ws()
            assert self.text[self.i] == ']'
            self.i += 1
            return out if schema else None
        if c == '"':
            return self.string(schema)
        start = self.i
        while self.i < len(self.text) and self.text[self.i] not in ',]} \r\n\t':
            self.i += 1
        return json.loads(self.text[start:self.i]) if schema else None


ROW = {k: True for k in ('bundle', 'task', 'resolved', 'status', 'duration_seconds',
                         'wall_seconds', 'test_exit_code', 'patch_chars', 'trace_path', 'skipped')}
ROW.update(error_message='error_category', exception='error_category')
TRACE = {'steps': [{'extra': {'event_type': True, 'elapsed_s': True},
                    'observation': {'extra': {'elapsed_s': True}}}]}


def project(p, schema):
    reader = Projection(p.read_text(encoding='utf-8'))
    out = reader.value(schema)
    reader.ws()
    assert reader.i == len(reader.text)
    return out, reader.skipped_strings


def percentile(values, p):
    x = sorted(values)
    t = (len(x) - 1) * p
    i = int(t)
    return x[i] + (x[min(i + 1, len(x) - 1)] - x[i]) * (t - i)


def main():
    old = json.loads((HERE / 'CODEX_RECONCILIATION_2026-10-26.json').read_text())
    original_prediction = HERE / old['prediction_file']
    assert fingerprint(original_prediction)['sha256'] == old['prediction_sha256']
    prediction_path = HERE / 'CODEX_RECONCILIATION_PREDICTION_2026-10-27.json'
    prediction = {
        'recorded_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'experiment': 'Friday optA, v2-k1024 versus ext-budgetaware-v2',
        'candidate_archive_sha256': '2db8ebc81aefd337b6b3a122e381190182bccdb10a4a2ced5c5b6e32631b8ca2',
        'pairs': 20, 'predicted_net_solves': -1,
        'predicted_summed_agent_time_change_pct': -6.0,
        'predicted_stable_task_paired_losses': 0,
        'predicted_rule_verdict': 'INCONCLUSIVE',
        'judgmental_net_range': [-3, 2], 'judgmental_time_change_pct_range': [-14, 2],
        'confidence': 'Low; judgmental ranges, not fitted prediction intervals.',
        'basis': '1024 can save meaningful time, but spill, fixed-cap recycling and reasoning truncation make a small solve loss plausible. Net -1 invokes the frozen inconclusive rule.',
        'result_blindness': 'Only existing plans, sizing metadata and the completed October 26 screen were read; no Friday result or kernel endpoint accessed.',
    }
    if not prediction_path.exists():
        with prediction_path.open('x', encoding='utf-8') as f:
            json.dump(prediction, f, indent=2)
    prediction = json.loads(prediction_path.read_text())

    # Safety fixture: opaque strings include escaped JSON-looking content.
    fixture = '{"runs":[{"task":"synthetic","patch":"DO_NOT_DECODE \\\"nested\\\":42","error_message":"Agent exceeded session timeout (1 min)","duration_seconds":2}],"thoughts":"DO_NOT_DECODE"}'
    check = Projection(fixture).value({'runs': [ROW]})
    assert check == {'runs': [{'task': 'synthetic', 'error_message': 'time_cap', 'duration_seconds': 2}]}

    readout_path = ROOT / 'eval/dev-loop/20261026-c32-7m/readout.json'
    readout = json.loads(readout_path.read_text())
    run = ROOT / readout['run_root']
    policy_path = ROOT / 'experiments/process-v1/policy.json'
    split_path = ROOT / 'official/competition/experiment-split-v1.json'
    excluded = set(json.loads(policy_path.read_text())['excluded_task_ids'])
    split = json.loads(split_path.read_text())
    for k in ('confirmation', 'singleton_sentinel'):
        excluded.update(x['instance_id'] for x in split['splits'][k])
    assert not excluded.intersection(PANEL)
    assert 'marshmallow_1524' not in PANEL
    rows, evidence, skipped, duplicates = {}, [], 0, []
    for source in readout['sources']:
        p = ROOT / source['path']
        fp = fingerprint(p)
        assert fp['sha256'] == source['sha256']
        evidence.append(fp)
        data, count = project(p, {'config': {'time_scale': True}, 'runs': [ROW]})
        skipped += count
        for row in data['runs']:
            key = (row['bundle'], row['task'])
            assert row['task'] in PANEL and row['bundle'] in (BASE, CAND)
            if key in rows:
                assert rows[key] == row, 'Conflicting duplicate metadata'
                duplicates.append(key)
            else:
                rows[key] = row
    assert set(rows) == {(b, t) for b in (BASE, CAND) for t in PANEL}
    episodes = []
    for (bundle, task), row in sorted(rows.items()):
        tail = row['trace_path'].split('/full54/', 1)[-1]
        path = run / tail
        assert path.is_file() and path.resolve().is_relative_to(run.resolve())
        data, count = project(path, TRACE)
        skipped += count
        evidence.append(fingerprint(path))
        prompts = [x['extra']['elapsed_s'] for x in data['steps'] if x.get('extra', {}).get('event_type') == 'task_prompt']
        assert len(prompts) == 1
        t0 = prompts[0]
        times = [v for x in data['steps'] for v in (x.get('extra', {}).get('elapsed_s'),
                 (x.get('observation') or {}).get('extra', {}).get('elapsed_s')) if isinstance(v, (int, float))]
        span = max(times) - t0
        cap = (360 if bundle == BASE else 315)
        gap = max(0, cap-span) if row.get('error_message') == 'time_cap' else 0
        agent = span + gap
        duration = row['duration_seconds']
        episodes.append({'bundle': bundle, 'task': task, 'resolved': row['resolved'],
                         'status': row['status'], 'exit': row['test_exit_code'],
                         'error_category': row.get('error_message'), 'duration_s': duration,
                         'observed_agent_span_s': span, 'silent_predeadline_s': gap,
                         'agent_s': agent, 'residual_s': duration-agent, 'pre_prompt_s': t0,
                         'final_patch_chars': row.get('patch_chars')})
    sums = {}
    for b in (BASE, CAND):
        rr = [x for x in episodes if x['bundle'] == b]
        sums[b] = {k: sum(x[k] for x in rr) for k in ('duration_s', 'observed_agent_span_s',
                    'silent_predeadline_s', 'agent_s', 'residual_s', 'pre_prompt_s')}
        sums[b].update(n=len(rr), solved=sum(x['resolved'] for x in rr),
                       timeouts=sum(x['error_category'] == 'time_cap' for x in rr),
                       cancellation_upper_accounting_bound_s=sum(x['residual_s'] for x in rr if x['error_category'] == 'time_cap'))
    mapped = {(x['bundle'], x['task']): x for x in episodes}
    wins = [t for t in PANEL if mapped[CAND, t]['resolved'] and not mapped[BASE, t]['resolved']]
    losses = [t for t in PANEL if mapped[BASE, t]['resolved'] and not mapped[CAND, t]['resolved']]
    stable_losses = sorted(set(losses).intersection(STABLE))
    flags = sorted({x['task'] for x in episodes if x['exit'] in (2, 4)})
    agent_change = 100*(sums[CAND]['agent_s']/sums[BASE]['agent_s']-1)
    duration_change = 100*(sums[CAND]['duration_s']/sums[BASE]['duration_s']-1)
    verdict = 'INCONCLUSIVE' if flags else ('PARK' if len(wins)<len(losses) or stable_losses or agent_change>0 else
              'ADVANCE' if agent_change<=-3 else 'INCONCLUSIVE')
    assert wins == readout['all']['wins'] and losses == readout['all']['losses']
    assert round(agent_change, 2) == readout['all']['agent_time_change_pct']
    assert round(duration_change, 2) == readout['all']['duration_change_pct']
    assert verdict == readout['verdict']
    saved_a = sums[BASE]['agent_s']-sums[CAND]['agent_s']
    saved_d = sums[BASE]['duration_s']-sums[CAND]['duration_s']
    rng = random.Random(20261027)
    draws = []
    for _ in range(5000):
        sample = [rng.choice(PANEL) for _ in PANEL]
        a = {b: sum(mapped[b,t]['agent_s'] for t in sample) for b in (BASE,CAND)}
        d = {b: sum(mapped[b,t]['duration_s'] for t in sample) for b in (BASE,CAND)}
        net = sum(int(mapped[CAND,t]['resolved'])-int(mapped[BASE,t]['resolved']) for t in sample)
        draws.append([net, 100*(a[CAND]/a[BASE]-1), 100*(d[CAND]/d[BASE]-1)])
    ci = {k: [percentile([x[i] for x in draws],.025),percentile([x[i] for x in draws],.975)]
          for i,k in enumerate(('net_solves','agent_time_change_pct','duration_change_pct'))}
    result = {
        'created_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'scope': 'CPU-only metadata reconciliation; no inference, GPU operations, Docker, uploads or bundle edits.',
        'provenance': evidence+[fingerprint(p) for p in (readout_path, policy_path, split_path, original_prediction, prediction_path, Path(__file__))],
        'opaque_strings_skipped_without_value_decoding': skipped,
        'historical_receipt': fingerprint(HERE/'CODEX_RECONCILIATION_2026-10-26.json'),
        'historical_cliff': old['cliff'], 'historical_runs': {n:r['aggregates'] for n,r in old['runs'].items()},
        'historical_gate_status': 'No new cutoff-tree fingerprints or independent cancellation timestamps; prior unknowns remain.',
        'yesterday_forecast': json.loads(original_prediction.read_text()),
        'next_forecast': prediction,
        'screen': {'sums':sums,'episodes':episodes,'wins':wins,'losses':losses,'ties':20-len(wins)-len(losses),
                   'net':len(wins)-len(losses),'stable_task_losses':stable_losses,'flagged_tasks':flags,
                   'agent_time_change_pct':agent_change,'duration_change_pct':duration_change,'verdict':verdict,
                   'duplicate_metadata_rows_identical':len(duplicates),
                   'saved_agent_s':saved_a,'saved_duration_s':saved_d,'saved_residual_s':saved_d-saved_a,
                   'agent_share_of_observed_duration_saving_pct':100*saved_a/saved_d,
                   'bootstrap_95_percentile':ci,'bootstrap_seed':20261027,'bootstrap_draws':5000,
                   'bootstrap_scope':'Task resamples within this exposed 20-task panel; excludes between-run and hosted drift.'},
        'friday_research_findings': {
            'optB_old_factor':1+duration_change/100,
            'optB_new_factor_max_to_meet_chain_095':.95/(1+duration_change/100),
            'confirmed_branch_expected_quota_h':4.1+2*11,
            'confirmed_branch_hard_cap_quota_h':2*(145+2*400)/60,
            'confirmation_readout_concerns':['Panel inferred from returned rows rather than frozen 54 tasks',
                 'Incomplete runs dropped; one complete run can produce CONFIRMED',
                 'Flags are reported but not required absent before positive verdict',
                 'WALL-SAFE EQUIVALENT label is based on net solves without a time/hosted completion gate'],
        },
        'checks': {'prior_forecast_hash_unchanged':True,'all_10_summary_hashes_match_readout':True,
                   'complete_20_pairs':True,'opaque_payload_projection_fixture':True,
                   'published_readout_reproduced':True,'no_kernel_endpoint_access':True},
    }
    target=HERE/'CODEX_RECONCILIATION_2026-10-27.json'
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps({k:result[k] for k in ('created_at_utc','next_forecast','checks','friday_research_findings')},indent=2))
    print(json.dumps({k:v for k,v in result['screen'].items() if k not in ('episodes',)},indent=2))


if __name__ == '__main__':
    main()
