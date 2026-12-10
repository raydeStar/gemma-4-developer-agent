"""CPU-only reconciliation of existing, already-sanitized timing metadata.

No model calls, raw traces, patches, test logs, task corpus, or current screen reads.
An absent stopwatch is not an invitation to invent a split. -- Thaddeus
"""
import collections
import datetime as dt
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SOURCE = ROOT / 'research/r21-reset-20261026/runs_extract.json'
NAMES = ['c32_r3', 'c32_r4', 'lean_r1', 'bf_l4']
V2 = 'ext-budgetaware-v2'
BF = 'ext-budgetfit-v5'
V5L = 'v5l-bflimits'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def episode(row, cap):
    """Last observed span plus silent pre-deadline time, not cancellation latency."""
    times = [s[k] for s in row.get('steps', []) for k in ('t', 'to')
             if isinstance(s.get(k), (int, float))]
    t0 = row.get('t0') or 0.0
    span = max(times, default=t0) - t0
    gap = max(0.0, cap - span) if row.get('err') == 'time_cap' else 0.0
    agent = span + gap
    dur = row['dur']
    return {
        'task': row['task'], 'bundle': row['bundle'], 'resolved': row['resolved'],
        'exit': row.get('exit'), 'error_category': row.get('err'),
        'duration_s': dur, 'outer_wall_s': row.get('wall'),
        'observed_agent_span_s': span, 'silent_predeadline_tail_s': gap,
        'accounted_agent_s': agent, 'trace_pre_prompt_s': t0,
        'unallocated_nonagent_s': dur - agent,
        'unallocated_after_trace_setup_s': dur - agent - t0,
        'end_event_type': row.get('steps', [{}])[-1].get('et'),
        'final_patch_chars': row.get('patch_chars'),
    }


def aggregate(rows):
    keys = ['duration_s', 'observed_agent_span_s', 'silent_predeadline_tail_s',
            'accounted_agent_s', 'trace_pre_prompt_s', 'unallocated_nonagent_s',
            'unallocated_after_trace_setup_s']
    out = {k: sum(r[k] for r in rows) for k in keys}
    out.update(n=len(rows), timeouts=sum(r['error_category'] == 'time_cap' for r in rows),
               solved=sum(r['resolved'] for r in rows),
               negative_residuals=sum(r['unallocated_nonagent_s'] < -0.01 for r in rows),
               negative_setup_residuals=sum(r['unallocated_after_trace_setup_s'] < -0.01 for r in rows),
               end_event_types=dict(collections.Counter(r['end_event_type'] for r in rows)),
               outer_wall_minus_duration_s=sum((r['outer_wall_s'] or r['duration_s']) - r['duration_s'] for r in rows))
    out['agent_share_of_duration_pct'] = 100 * out['accounted_agent_s'] / out['duration_s']
    out['postdeadline_cancellation_upper_accounting_bound_s'] = sum(
        max(0, r['unallocated_nonagent_s']) for r in rows if r['error_category'] == 'time_cap')
    out['non_timeout_without_final_event_n'] = sum(
        r['error_category'] != 'time_cap' and r['end_event_type'] != 'final' for r in rows)
    return out


def quantile(xs, p):
    xs = sorted(xs)
    pos = (len(xs) - 1) * p
    a = int(pos)
    return xs[a] + (xs[min(a + 1, len(xs) - 1)] - xs[a]) * (pos - a)


def main():
    raw = json.loads(SOURCE.read_text(encoding='utf-8'))['runs']
    excluded = set(json.loads((ROOT / 'experiments/process-v1/policy.json').read_text())['excluded_task_ids'])
    split = json.loads((ROOT / 'official/competition/experiment-split-v1.json').read_text())
    for kind in ('confirmation', 'singleton_sentinel'):
        excluded.update(r['instance_id'] for r in split['splits'][kind])
    receipt = {
        'created_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'scope': 'Only four historical runs; existing sanitized metadata; CPU arithmetic and filename inventory.',
        'raw_trace_or_log_content_read': False, 'running_screen_or_hosted_status_accessed': False,
        'source': {'path': str(SOURCE.relative_to(ROOT)), 'sha256': sha(SOURCE)},
        'script_sha256': sha(Path(__file__)),
        'prediction_file': 'CODEX_RECONCILIATION_PREDICTION_2026-10-26.json',
        'prediction_sha256': sha(OUT / 'CODEX_RECONCILIATION_PREDICTION_2026-10-26.json'),
        'prediction': json.loads((OUT / 'CODEX_RECONCILIATION_PREDICTION_2026-10-26.json').read_text()),
        'accounting_definition': {
            'observed_span': 'max(step.t, step.to) - task_prompt.t0',
            'silent_tail': 'max(cap - observed_span, 0) only for explicit time_cap',
            'agent': 'observed_span + silent_tail; missing unlogged finalization/cancellation is not measured',
            'residual': 'summary duration - accounted agent; setup/validation/cleanup and unlogged finalization mixed',
            'cancellation_latency': 'NOT_IDENTIFIED: no agent-end/cancellation-acknowledgment timestamp in sanitized input',
            'counterfactual_duration': 'D - A + min(A, new_cap), holding residual fixed; scenario, not measured treatment',
        },
        'runs': {}, 'cap_projections': [], 'cliff': {}, 'late_successes': [],
        'conclusions': {
            'cliff_claim_verdict': 'WEAKENS: agent arithmetic reproduced; total-duration scenario shifts upward and cannot establish a hosted threshold.',
            'cancellation_gate': 'PARTIALLY_IDENTIFIABLE: silent pre-deadline time reconciled; actual cancellation latency and setup/validation split not independently measured.',
            'tree_gate': 'UNKNOWN: no timestamped cutoff/final fingerprint pair in inspected metadata; no checkpoint-named files found in four roots.',
            'hosted_wall_caution': 'Bench duration includes Phase 2 verification; prior official-source research says hosted 12-hour generation excludes patch validation. Total bench duration is a proxy, not the hosted wall.',
        },
    }
    data = {}
    for name in NAMES:
        run = raw[name]
        rows = [episode(r, run['cap_s']) for r in run['rows']
                if not r.get('infra') and r.get('task') not in excluded]
        data[name] = {b: {r['task']: r for r in rows if r['bundle'] == b} for b in run['bundles']}
        # -1 with no patch/time cap is a retained agent failure, not an evaluator flag.
        flags = {r['task'] for r in rows if r['exit'] in (2, 4)}
        sensitivity_excluded = flags | {'marshmallow_1524'}
        record = {'root': run['root'], 'scale': run['time_scale'], 'cap_s': run['cap_s'],
                  'evaluator_flagged_pairs': sorted(flags), 'exposure_flagged_pairs': sorted({'marshmallow_1524'} & {r['task'] for r in rows}),
                  'aggregates': {}, 'episodes': rows}
        for b in run['bundles']:
            br = list(data[name][b].values())
            clean = [r for r in br if r['task'] not in sensitivity_excluded]
            record['aggregates'][b] = {'all_metadata': aggregate(br), 'sensitivity': aggregate(clean)}
            for label, cohort in [('all_metadata', br), ('sensitivity', clean)]:
                for minutes in (7.0, 7.5):
                    cap = 60 * minutes * run['time_scale']
                    a, d = sum(r['accounted_agent_s'] for r in cohort), sum(r['duration_s'] for r in cohort)
                    saving = sum(max(0, r['accounted_agent_s'] - cap) for r in cohort)
                    p = {'run': name, 'bundle': b, 'cohort': label, 'n': len(cohort), 'new_minutes': minutes,
                         'new_scaled_cap_s': cap, 'saved_agent_seconds_fixed_path': saving,
                         'agent_saving_pct': 100 * saving / a, 'total_duration_saving_pct_fixed_residual': 100 * saving / d,
                         'relative_percent_transmission_pct': 100 * a / d,
                         'seconds_transmission_pct_fixed_residual': 100.0,
                         'projected_duration_s': d-saving, 'projected_agent_s': a-saving}
                    if V2 in data[name]:
                        controls = [data[name][V2][r['task']] for r in cohort]
                        p['projected_agent_vs_v2_pct'] = 100 * ((a-saving)/sum(r['accounted_agent_s'] for r in controls)-1)
                        p['projected_duration_vs_v2_pct'] = 100 * ((d-saving)/sum(r['duration_s'] for r in controls)-1)
                    receipt['cap_projections'].append(p)
            if b == 'v2-c32':
                cut = 7 * 60 * run['time_scale']
                for r in clean:
                    if r['resolved'] and r['accounted_agent_s'] > cut:
                        receipt['late_successes'].append({
                            'run': name, 'task': r['task'], 'cutoff_s': cut,
                            'observed_agent_span_s': r['observed_agent_span_s'],
                            'final_patch_chars': r['final_patch_chars'],
                            'cutoff_tree_or_patch_fingerprint': None,
                            'tree_difference': 'UNKNOWN',
                        })
        root = ROOT / run['root']
        files = [p for p in root.rglob('*') if p.is_file()]
        # Names only. Never open per-task verification logs or mixed trace files.
        checkpoint_names = [str(p.relative_to(root)) for p in files
                            if any(w in p.name.lower() for w in ('checkpoint', 'tree_hash', 'patch_hash', 'state_hash', 'snapshot_hash'))]
        record['filename_inventory'] = {'file_count': len(files), 'extensions': dict(collections.Counter(p.suffix for p in files)),
                                        'checkpoint_hash_named_files': checkpoint_names}
        receipt['runs'][name] = record

    # Same 54 task identities, but separate dates and different original caps.
    controls = data['c32_r3'][V2]
    bf, v5l = data['bf_l4'][BF], data['bf_l4'][V5L]
    ids = sorted(set(controls) & set(bf) & set(v5l))
    flags = {t for t in ids if any(x[t]['exit'] in (2, 4) for x in (controls, bf, v5l))}
    for label, tasks in [('all_metadata', ids), ('sensitivity', [t for t in ids if t not in flags | {'marshmallow_1524'}])]:
        triples = []
        for t in tasks:
            c, b, v = controls[t], bf[t], v5l[t]
            ba, va = min(b['accounted_agent_s'], 408), min(v['accounted_agent_s'], 408)
            triples.append([c['accounted_agent_s'], ba, va, c['duration_s'],
                            b['unallocated_nonagent_s']+ba, v['unallocated_nonagent_s']+va,
                            b['duration_s'], v['duration_s']])
        def stats(xs):
            sums = [sum(r[i] for r in xs) for i in range(8)]
            return [sums[1]/sums[0], sums[2]/sums[0], sums[4]/sums[3], sums[5]/sums[3],
                    sums[6]/sums[3], sums[7]/sums[3]]
        point = stats(triples)
        rng = random.Random(20261026)
        draws = [stats([rng.choice(triples) for _ in triples]) for _ in range(5000)]
        names = ['bf_agent_408_ratio', 'v5l_agent_408_ratio', 'bf_total_408_ratio', 'v5l_total_408_ratio',
                 'bf_total_observed_480_vs_v2_408_ratio', 'v5l_total_observed_480_vs_v2_408_ratio']
        receipt['cliff'][label] = {'n': len(tasks), 'excluded_sensitivity_pairs': sorted(flags | {'marshmallow_1524'}),
                                  'bootstrap_unit': 'task, 5000 paired resamples; no cross-run or hosted-drift uncertainty',
                                  'bootstrap_seed': 20261026,
                                  'ratios': {name: {'point': point[i], 'bootstrap_percentile_95': [quantile([d[i] for d in draws], .025), quantile([d[i] for d in draws], .975)]} for i, name in enumerate(names)}}
    # Internal arithmetic checks only; no harness execution or task consumption.
    for run in receipt['runs'].values():
        for r in run['episodes']:
            assert abs(r['duration_s'] - r['observed_agent_span_s'] - r['silent_predeadline_tail_s'] - r['unallocated_nonagent_s']) < 1e-6
            assert r['unallocated_nonagent_s'] >= 0
    assert receipt['cliff']['all_metadata']['n'] == 54
    assert receipt['cliff']['sensitivity']['n'] == 52
    assert len(receipt['late_successes']) == 9
    receipt['verification'] = {'duration_identity': 'PASS for all 278 historical episodes',
                               'nonnegative_residuals': 'PASS', 'cliff_common_task_counts': [54, 52],
                               'late_success_observations': 9, 'late_success_distinct_tasks': 7}
    output = OUT / 'CODEX_RECONCILIATION_2026-10-26.json'
    output.write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
    write_report(receipt)
    print(json.dumps({'receipt': str(output), 'cliff': receipt['cliff'], 'late_successes': receipt['late_successes']}, indent=2))


def write_report(r):
    lines = [
        '| Decision / question | Reconciled answer |',
        '|---|---|',
        '| Cap savings reaching total task duration | About **92–96% of the percentage saving**, conditional on unchanged overhead. In seconds, fixed-overhead accounting transfers **100%**; actual changed-cap transfer is unmeasured. |',
        '| Anthropic cliff bracket | **Weakens**, rather than validates, a hosted cliff at 0.925–0.96. Agent-only arithmetic reproduces **0.9251–0.9579**; corresponding total-duration scenario is **(0.9540, 0.9959]**, sensitivity **(0.9613, 1.0040]**. Neither is a measured hosted threshold. |',
        '| Cancellation / non-agent gate | Silent time before the deadline is reconciled below. Actual cancellation latency cannot be separated from setup, validation and cleanup with the available timestamps. |',
        '| Late-success tree comparison | **Unknown for all nine late successful observations (seven distinct tasks)**. No cutoff/final fingerprint pair is available in inspected metadata. |',
        '| Frozen screen prediction | **Net 0 solves; summed agent time −5%; zero stable-task losses → ADVANCE**, conditional on a complete evaluable panel. Low confidence. Frozen at **2026-10-26 16:40:25 UTC / 10:40:25 MDT**. |',
        '',
        '| Historical run / arm | N | Summary duration D (s) | Observed agent span L (s) | Silent pre-deadline tail G (s) | Setup/validation/cleanup residual O (s) | Post-deadline cancellation C (s), accounting bound |',
        '|---|---:|---:|---:|---:|---:|---:|',
    ]
    for name, run in r['runs'].items():
        for b, views in run['aggregates'].items():
            a = views['all_metadata']
            lines.append(f"| {name} / {b} | {a['n']} | {a['duration_s']:.2f} | {a['observed_agent_span_s']:.2f} | {a['silent_predeadline_tail_s']:.2f} | {a['unallocated_nonagent_s']:.2f} | 0–{a['postdeadline_cancellation_upper_accounting_bound_s']:.2f}; included in O |")
    lines += [
        '',
        '| 8 → 7 minute cap scenario / arm | N | Saved agent seconds | Agent saving | Total-duration saving | Percentage transmission | Projected total vs paired v2 |',
        '|---|---:|---:|---:|---:|---:|---:|',
    ]
    for p in r['cap_projections']:
        if p['bundle'] not in ('v2-c32', 'v2-c32-lean', BF) or p['new_minutes'] != 7:
            continue
        comparator = f"{p['projected_duration_vs_v2_pct']:+.2f}%" if 'projected_duration_vs_v2_pct' in p else 'not paired with v2'
        lines.append(f"| {p['run']} / {p['bundle']} / {p['cohort']} | {p['n']} | {p['saved_agent_seconds_fixed_path']:.2f} | {p['agent_saving_pct']:.2f}% | {p['total_duration_saving_pct_fixed_residual']:.2f}% | {p['relative_percent_transmission_pct']:.2f}% | {comparator} |")
    lines += [
        '',
        '| Cliff calculation, units of r3 v2 | Budget-fit, finished twice | v5l, timed out | Conditional finish/timeout bracket |',
        '|---|---:|---:|---|',
    ]
    for cohort, label in [('all_metadata', '54 task metadata'), ('sensitivity', '52 task sensitivity')]:
        z = r['cliff'][cohort]['ratios']
        for prefix, description in [('agent', 'agent-only, clipped to 408 s'), ('total', 'total duration, clipped agent + retained residual')]:
            a, b = z[f'bf_{prefix}_408_ratio']['point'], z[f'v5l_{prefix}_408_ratio']['point']
            lines.append(f'| {label}: {description} | {a:.4f} | {b:.4f} | ({a:.4f}, {b:.4f}] |')
    z = r['cliff']['all_metadata']['ratios']
    lines.append(f"| Observed total durations, original unequal caps 480 vs 408 s | {z['bf_total_observed_480_vs_v2_408_ratio']['point']:.4f} | {z['v5l_total_observed_480_vs_v2_408_ratio']['point']:.4f} | Not comparable as a cap-normalized bracket |")
    lines += [
        '',
        '| Late c32 success | Run | Scaled 7-minute cutoff (s) | Last observed span (s) | Final patch characters | Cutoff tree / patch fingerprint |',
        '|---|---|---:|---:|---:|---|',
    ]
    for x in r['late_successes']:
        lines.append(f"| {x['task']} | {x['run']} | {x['cutoff_s']:.0f} | {x['observed_agent_span_s']:.2f} | {x['final_patch_chars']} | unavailable; difference unknown |")
    lines += ['', '''# Codex reconciliation — 26 October 2026

## Accounting and what remains identifiable

This is a CPU-only reconciliation of the four requested historical runs, using Anthropic's existing structural metadata extract. It is an independent recomputation of the arithmetic, **not an independent extraction of raw traces**. No current kernel, screen outputs, hosted status, model, bundle, patch text, thoughts, test output or task corpus was opened or changed. The filename inventories are confined to the four historical roots. Earlier reviews are preserved.

For each episode, let `D` be summary duration, `L = max(step elapsed, observation elapsed) − task_prompt elapsed`, `G = max(cap − L, 0)` for an explicitly time-capped episode and zero otherwise, `A = L + G`, and `O = D − A`. Thus **D = L + G + O**. Original scaled caps are 408 s for r3, 360 s for r4 and lean, and 480 s for budget-fit/v5l. This reproduces Anthropic's agent timing to rounding.

**G is the unobserved interval leading up to cancellation, not evidence that cancellation itself took that long.** Across all arms it totals 2,886.10 seconds. Calling those seconds setup or post-timeout cleanup would undercount active budget consumption. Conversely, the post-deadline cancellation duration is not logged independently in this extract. The `C` column gives zero to the whole residual on explicitly timed-out episodes; it is an accounting ceiling under the stated timing approximation, not an estimate. Setup/validation/cleanup excluding that cancellation is `O − C`. Non-timeout unlogged finalization also remains in O.

Trace pre-prompt setup supplies a directly observed *part* of O: v2/c32 r3 75.92/76.10 s; r4 102.61/102.72 s; v2/lean 230.52/230.57 s; budget-fit/v5l 504.63/505.73 s. These are totals, not per-task averages. They cannot separate all environment setup from final verification. The 278 records include 20 non-timeout episodes without a final-event endpoint, another reason not to claim exact agent-end measurements. Outer `wall_seconds` adds only 0.56–3.41 s per complete arm beyond summed summary durations.

The pinned `swegemma-0.2.11` wheel explains the missing boundary: `harness/agent_runner.py` starts the trace after sandbox creation (493–500), records the task prompt (748–752), uses an async timeout (718–727), catches timeout (1026–1031), then calls `stop_agent_session` (1045–1046). `context.py` holds actual start/end monotonic times (183–193), but they are absent from the sanitized extract. `evaluate.py` starts task timing at 233 and passes that original timer into Phase 2 verification at 353–377. Consequently neither last-event time nor summary duration alone identifies cancellation acknowledgment. **The retrospective gate is closed as far as these artifacts permit: the silent tail is accounted for; the exact three-way split is explicitly not identifiable.**

## How much cap saving survives overhead

For identical trajectories and fixed overhead, `S = Σmax(A − new_cap, 0)` and `D_new = D − S`. Every second saved in A then saves one second in D. The ratio of *percentage* reductions is `(S/D)/(S/A) = A/D`, about 92–96% here. This distinction prevents treating overhead as if it consumes 4–8% of saved seconds. If cancellation, validation, setup or trajectory changes, actual transfer is `S − ΔO`; these archives do not measure ΔO for a newly cut cap.

The 7-minute cap removes a plausible 6.50% and 6.66% of c32 total duration in r3 and r4 respectively (6.54% and 6.23% in sensitivity views). **Against v2, however, the projected full54 advantage is only 0.87% raw / 0.67% sensitivity**, whereas r4 is about 12.6% faster. The swing panel and full54 are different task mixtures, so this is not a stable hosted saving. Seven-and-a-half-minute projections are retained in the JSON; their raw c32 total savings are only 2.64% r3 and 2.90% r4. The current 7-minute screen therefore has a plausible time-saving mechanism, but neither score preservation nor hosted sufficiency follows.

All negative agent outcomes remain in the raw metadata accounting, including `exit=-1` no-patch/time-cap failures. Sensitivity removes paired evaluator flags (`exit=2/4`) and the previously exposure-flagged task: r3 54→52, r4 16→15, lean 15→14, budget-fit/v5l 54→52. This is a sensitivity analysis, not a new validation cohort or deletion of failures.

## Does this validate Anthropic's cliff?

**It weakens the claimed narrow hosted bracket.** I reproduce 0.9251 for budget-fit and 0.9579 for v5l using agent-only timing capped counterfactually at 408 seconds. Carrying each run's own non-agent residual through the same calculation gives **(0.9540, 0.9959]** in total-duration units. Removing the two flagged/exposed pairs gives **(0.9613, 1.0040]**. Budget-fit's original residual is 1,103.02 seconds against v2's 641.45; v5l's is 1,283.51. Omitting that difference moves the apparent edge downward.

The raw 54-task total-duration endpoint bootstrap intervals are budget-fit **[0.8944, 1.0201]** and v5l **[0.9236, 1.0760]**, from 5,000 paired task resamples with seed 20261026. These are uncertainty intervals for cross-run bench ratios; **they are not a confidence interval for a hosted cliff**. They exclude scorer drift and changes in trajectory caused by the counterfactual cap. Two hosted completions share one bench estimate here, rather than providing two independent time calibrations. Skill/runtime differences in v5l further weaken its use as an upper boundary.

There is also a clock distinction: local summary duration includes Phase 2 verification. The existing [official-source timing review](../r7-hosted-timing-model-20261017.md), section 1, records that hosted sandbox setup counts toward the 12-hour patch-generation budget while patch validation does not. I did not refresh those online rules during this restricted audit. Thus total bench duration is the requested accounting proxy, **not a directly measured 12-hour hosted charge**. The actual generation-only bracket is not identifiable from these aggregates. These data neither establish that v2 must time out nor calibrate a 15–35% completion probability.

## Late source state

The nine observations above are the late successes after the scaled 7-minute cutoff in the sensitivity cohorts. The available metadata gives final patch sizes but no size/hash/tree snapshot at the cutoff. The four root inventories contain no checkpoint/tree-hash/patch-hash named files; the structural extract supplies no time-indexed tree fingerprints. This is a statement about inspected metadata, not proof that every possible file elsewhere was searched.

**I cannot establish that any final tree differs from, or equals, its cutoff tree.** A late editing-tool event or a command category can identify possible mutation, but cannot prove a net tree difference or that the change was necessary. Equal patch sizes alone would not prove equality either. I have not converted either provider's command classification into state proof, and have not reopened command arguments or patch content to try to reconstruct it.

## Prediction locked before this reconciliation was completed

The separate [prediction receipt](CODEX_RECONCILIATION_PREDICTION_2026-10-26.json) was written at 16:40:25 UTC before reading any screen results and was preserved unchanged:

- Candidate `v2-c32-7m`, SHA-256 `12034feb341912684c63cea492ffc29e18d0fd2e3b5f727961ca8ac9eca20b6d`, against `ext-budgetaware-v2` on the frozen 20 tasks.
- **Net solves: 0. Summed agent-time change: −5%**, i.e. `ΔΣA = −0.05 × ΣA_v2`; **zero stable-task paired losses**.
- **Rule prediction: ADVANCE**, conditional on all 20 pairs being evaluable. An incomplete panel is INCONCLUSIVE under the frozen rule.
- Low confidence: judgmental plausible net range −3 to +3 and time change −12% to +3%; these are not fitted statistical intervals. Existing c32 gains can offset cap losses, but one stable-task loss reverses the verdict.

ADVANCE here is a prediction of the screen rule, not promotion, final selection or upload authorization. The running kernel was neither touched nor awaited. No anchor result was inspected.

## Receipt and verification

Reproduce with [reconcile_accounting.py](reconcile_accounting.py), using only the existing sanitized [runs_extract.json](../r21-reset-20261026/runs_extract.json). The [JSON receipt](CODEX_RECONCILIATION_2026-10-26.json) records input/script/prediction hashes, full per-episode numeric accounting, both cohorts, 7.0/7.5 projections, bootstrap settings and filename inventories. CPU arithmetic checks verify the duration identity and nonnegative residual for all 278 records, 54/52 matched cliff cohorts and nine late observations. No harness was run. No amount of decimals can replace a missing stopwatch.
''']
    (OUT / 'CODEX_RECONCILIATION_2026-10-26.md').write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    main()
