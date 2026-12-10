"""Summarize retained CT-PROXY evidence without launching anything."""
import collections
import datetime
import hashlib
import json
import pathlib
import re
import shutil

ROOT = pathlib.Path(r'C:\Users\Ayric\Documents\Codex\2026-10-06\task')
SOURCE = ROOT / 'ctproxy-owner-resume-2026-10-06'
DEST = pathlib.Path(__file__).resolve().parent


def main():
    plan = json.loads((SOURCE / 'plan.json').read_text())
    attempts = []
    results = []
    for folder in sorted(SOURCE.glob('A[12]-*')):
        receipt_file = folder / 'terminal-receipt.json'
        assert receipt_file.exists(), 'Owned process must reach terminal receipt before final reporting.'
        receipt = json.loads(receipt_file.read_text())
        state = receipt['state']
        log = (folder / 'terminal.log').read_text()
        anchors = []
        for line_number, line in enumerate(log.splitlines(), 1):
            if any(needle in line for needle in ['Model loading took', 'Loading weights took', 'OutOfMemoryError', 'out of memory', 'No available memory', 'Not enough memory', 'not enough memory', 'text-only mode', 'profiling', 'Error', 'CT_WEIGHT_ADMISSION']):
                anchors.append({'line': line_number, 'text': line[:800]})
        verified_memory_error = bool(re.search(r'OutOfMemoryError|CUDA out of memory|No available memory for.*cache|Not enough memory.*cache|not enough memory.*cache', log))
        loading = re.search(r'Model loading took ([0-9.]+) GiB memory and ([0-9.]+) seconds', log)
        attempt = {
            'name': folder.name, 'status': receipt['status'], 'stage': state.get('stage'),
            'offload_GiB': receipt['offload_GiB'], 'seconds': receipt['elapsed_seconds'],
            'owned_pgid': receipt['owned_pgid'], 'owned_group_absent': receipt['owned_group_absent'],
            'readiness': state.get('readiness', 'NOT_MEASURED'), 'verified_memory_error': verified_memory_error,
            'framework_reported_loading_GiB': float(loading.group(1)) if loading else None,
            'framework_reported_loading_seconds': float(loading.group(2)) if loading else None,
            'error': state.get('error'), 'physical_peak_used_MiB': receipt['sampled_physical_peak_used_MiB'],
            'physical_peak_scope': receipt['peak_limitation'] + '; whole-device usage, includes other desktop allocations',
            'framework_free_total_before_bytes': state.get('framework_free_total_before'),
            'framework_free_total_after_bytes': state.get('framework_free_total_after'),
            'actual_weight_skip_inspection': state.get('actual_weight_skip_inspection', 'NOT_MEASURED'),
            'viability': state.get('viability', 'NOT_RUN'), 'log_anchors': anchors,
        }
        attempts.append(attempt)
        results.extend(state.get('rows', []))
    cohort = json.loads((ROOT / 'ctproxy-execution-2026-10-06/CT-rendered-cohort.json').read_text())
    by_index = {r['index']: r for r in results}
    groups = {'failure_originals': [], 'derived_C01_substitutions': [], 'clean_controls': []}
    for row in cohort['rows']:
        group = 'derived_C01_substitutions' if row['context'] == 'C01_system' else ('clean_controls' if row['role'] == 'clean_control' else 'failure_originals')
        result = by_index.get(row['index'])
        groups[group].append({'index': row['index'], 'case_id': row['case_id'], 'context': row['context'], 'role': row['role'], 'CT_prefix_sha256': row['CT_prefix_sha256'], 'CT_prefix_tokens': row['CT_prefix_tokens'], 'template_sha256': cohort['template_sha256'], 'tokenizer_sha256': cohort['tokenizer_sha256'], 'status': 'MEASURED' if result else 'NOT_EXECUTED', 'result': result})
    now = datetime.datetime.now(datetime.timezone.utc)
    started = datetime.datetime.fromisoformat(plan['started_utc_conservative'])
    prior = json.loads((ROOT / 'ctproxy-textonly-guarded-2026-10-06/cumulative-cost-ledger.json').read_text())
    ledger = {
        'label': 'CT-PROXY', 'started_utc_conservative': started.isoformat(), 'reported_utc': now.isoformat(),
        'inclusive_deadline_utc': plan['inclusive_stop_utc'], 'current_wall_seconds_upper_bound': (now-started).total_seconds(),
        'new_owned_GPU_supervisor_seconds': sum(a['seconds'] for a in attempts),
        'new_load_attempts': len(attempts), 'new_context_observations': len(results),
        'prior_active_seconds_to_prior_report': prior['cumulative_observed_active_wall_seconds_to_report'],
        'prior_GPU_seconds': prior['prior_owned_GPU_seconds'] + prior['new_GPU_seconds'],
        'prior_clock_or_failure_records_reset': False, 'cloud_launches': 0, 'monetary_cost': 'UNMEASURED',
    }
    last = attempts[-1]
    complete = last['status'] == 'COMPLETE' and len(results) == 17
    blocker = None if complete else (last['error'] or last['status'])
    recommendation = 'STOP; preserve this result. Any further execution needs a separately bounded authorization and a source-grounded admission fix if applicable.' if not complete else 'STOP this window; retain the working overlay for a separately authorized next study. No hosted or promotion inference.'
    report = {
        'label': 'CT-PROXY', 'status': 'COMPLETE' if complete else 'BLOCKED', 'blocker': blocker,
        'authorization': json.loads((SOURCE / 'execution-authorization-receipt.json').read_text()),
        'attempts': attempts, 'groups': groups, 'ledger': ledger, 'deviations': plan['deviations'],
        'cleanup': json.loads((SOURCE / 'cleanup-confirmation.json').read_text()),
        'A2': 'Not invoked: no verified memory-error trigger' if len(attempts)==1 and not last['verified_memory_error'] else 'See every separately retained attempt',
        'supported_context': '17408 configured; actual support unproven' if not complete else 'See actual 16384-input/1024-output viability receipt; maximum context remains unknown',
        'episode_estimate': 'Unavailable without measured prefill/decode rates. Forty 4096-token thinking budgets total 163840 thinking tokens. With an assumed 1024 answer tokens per turn, generated total is 204800. For 16384 input tokens per turn: estimate seconds = 655360/prefill_tps + 204800/decode_tps, excluding tool time and context growth. Combined 16384+5120 does not fit configured 17408; this is extrapolation only, not a supported episode.',
        'weight_coverage_adjudication': json.loads((SOURCE / 'weight-coverage-adjudication.json').read_text()),
        'reusable_guard_correction': 'ct_worker_guard_correction-DRAFT.py has four CPU synthetic checks only; frozen executed runner/worker unchanged, no further GPU execution authorized',
        'unknowns': ['engine readiness and returned-engine vision/meta inspection if absent', 'top20 probabilities for unexecuted contexts', 'prefill/decode throughput and observed supported context if not measured', 'Kaggle base/hardware and parser/numerical equivalence', 'hosted failure frequency and private-set behavior'],
        'recommendation': recommendation,
    }
    (SOURCE / 'report.json').write_text(json.dumps(report, indent=2))
    (SOURCE / 'cumulative-cost-ledger.json').write_text(json.dumps(ledger, indent=2))
    (SOURCE / 'results-groups.json').write_text(json.dumps(groups, indent=2))
    text = [f"CT-PROXY — {report['status']}. Exact blocker: {blocker or 'none'}.", '',
        'Direct owner authorization was executed through the normal tool path. The earlier automatic-review denial remains unchanged. No renewed denial or manual approval prompt surfaced.', '',
        'Completed: current Hope process/overlay check; exact saved starter no-deps force-reinstall of 41 V25 wheels; V25 import/precedence and unchanged installed-source admission; guarded CPU spawn/import check; one GPU-only text-only load with parent-owned receipts and physical NVML telemetry. Critical pins: vLLM 0.19.1, Transformers 5.13.1, compressed-tensors 0.15.0.1, xgrammar 0.2.5.post1. The official checkpoint and parsers remain retained. pip-check exits 1, including xgrammar Transformers<5 versus 5.13.1, ADK/base version conflicts, and unused harness dependencies; full negatives are in overlay-pip-check.log.', '',
        '| Attempt | Outcome | Seconds | Sampled physical peak MiB | Verified memory error |', '|---|---|---:|---:|---|']
    for a in attempts:
        text.append(f"| {a['name']} | {a['status']} / {a['stage']} | {a['seconds']:.3f} | {a['physical_peak_used_MiB']} | {a['verified_memory_error']} |")
    text.extend(['', f"Framework loading reported {last['framework_reported_loading_GiB']}GiB in {last['framework_reported_loading_seconds']}s. Framework allocation and physical VRAM are distinct. The raw framework loading statement and timed NVML device samples are retained with line anchors. The NVML maximum is a 2-second sampled whole-device maximum, not a continuous process-exclusive peak.", '',
        report['A2'] + '. A timeout/bootstrap failure is not OOM.', '',
        'The coverage hook returned 1082 loaded text parameter names. Its 360 unmatched names are V25 runtime attention placeholders initialized by create_weights and deleted during postprocessing; they do not establish missing checkpoint weights. The frozen r1 inspector used an overly strict pre-postprocessing assertion. That scaffolding flaw is preserved and explicitly annotated; no successful postprocessed inspection is claimed.', '',
        'Cohort groups remain separate: ' + '; '.join(f"{name} {sum(r['status']=='MEASURED' for r in rows)}/{len(rows)} measured" for name,rows in groups.items()) + '. Raw top20 entries exist only for actual measured rows. Context/template/tokenizer identities remain bound to retained LOCAL-ONLY origins; these are not hosted failure-frequency observations.', '',
        'Throughput/context/episode: ' + report['supported_context'] + '. ' + report['episode_estimate'], '',
        'Starter deviations: ' + '; '.join(plan['deviations']) + '. No HOSTED-EXACT claim.', '',
        f"Cleanup: owned groups absent={all(a['owned_group_absent'] for a in attempts)}. Reusable isolated overlay/cache and scripts are retained at /tmp/ctproxy-owner-resume-2026-10-06 and the dated artifact directory. Shared base metadata and prior time/failure/denial records recheck unchanged; no unrelated process was killed. No alternate model/runtime, fresh tasks, graders, dispatch, production change, fingerprint execution or Kaggle submission occurred.", '',
        f"Time: {ledger['current_wall_seconds_upper_bound']:.3f}s upper-bound wall duration from conservative 21:47 UTC start ; 45-minute inclusive cap 22:32 UTC. New owned GPU supervisor duration {ledger['new_owned_GPU_supervisor_seconds']:.3f}s. Prior cost and failure receipts remain separate.", '', report['reusable_guard_correction'], '', recommendation])
    (SOURCE / 'report.md').write_text('\n'.join(text))
    assert now < datetime.datetime.fromisoformat(plan['inclusive_stop_utc'])
    for file in SOURCE.rglob('*'):
        if file.is_file() and '__pycache__' not in file.parts:
            target = DEST / file.relative_to(SOURCE)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target)
    print(json.dumps({'report':str(DEST/'report.md'), 'status':report['status'], 'blocker':blocker, 'attempts':len(attempts), 'observations':len(results)}))


if __name__ == '__main__':
    main()
