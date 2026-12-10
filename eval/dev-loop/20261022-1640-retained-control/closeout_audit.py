"""CPU-only evidence closeout. No model startup, requests, retries, or mutations to the freeze."""
from datetime import datetime, timezone
from pathlib import Path
import json

from common import OUT, ROOT, load, members, save, sha


def main():
    plan = load(OUT / 'continuation.json')
    prior = ROOT / plan['prior_path']
    closeout = load(OUT / 'local-closeout.json')
    assert closeout['state'] == 'INFRASTRUCTURE_ERROR'
    assert load(OUT / 'startup-preflight.json')['ready']
    for rel, digest in load(OUT / 'code-freeze.json').items():
        assert sha(ROOT / rel) == digest, rel
    prior_evidence = load(prior / 'evidence-hashes.json')
    for rel, digest in prior_evidence.items():
        assert sha(prior / rel) == digest, rel
    for name, record in load(OUT / 'source-binding.json').items():
        assert sha(OUT / name) == record['sha256'] == sha(ROOT / record['source']), name
    frozen = load(OUT / 'plan.json')
    assert members(OUT / 'fixture') == frozen['fixture_members']
    assert members(ROOT / frozen['bundle']) == frozen['bundle_members']
    assert members(ROOT / 'submissions/v2-locator-activation-20261022') == frozen['parked_candidate_members']
    old_runtime = load(prior / 'local-runtime.json')
    runtime = load(OUT / 'local-runtime.json')
    for key in ['files', 'command', 'backend', 'mtp', 'reasoning_budget', 'context', 'concurrency', 'sampling']:
        assert runtime[key] == old_runtime[key], key
    absent = ['driver-console.log', 'local', 'retained-readout.json', 'local-serving-observation.json']
    assert all(not (OUT / path).exists() for path in absent)
    release = json.loads((OUT / 'release-verification.json').read_text(encoding='utf-8-sig'))
    assert release['owned_processes_alive'] == [] and release['port_8022'] == []
    log = (OUT / 'local-server.log').read_text()
    assert 'invalid vector subscript' in log and 'failed to load draft model' in log
    assert 'processing task' not in log and 'model loaded' not in log
    old_row = load(prior / 'adjudication.json')['rows'][0]
    mechanism = load(prior / 'mechanism-evidence.json')[0]
    compacted_actions = [
        {key: event.get(key) for key in ['call', 'tool', 'arguments', 'status']}
        for event in mechanism['tool_events'] if event['call'] > 20
    ]
    dependencies = {
        p.relative_to(ROOT).as_posix(): sha(p)
        for p in sorted(Path(runtime['command'][0]).parent.glob('*.dll'))
    }
    save(OUT / 'dependency-snapshot.json', {
        'purpose': 'CPU-only current DLL hashes for future startup investigation; no historical hash comparison available.',
        'files': dependencies,
    })
    used = plan['prior_gpu_seconds_today'] + closeout['owned_gpu_seconds']
    decision = {
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'decision': 'INCONCLUSIVE_RETAINED_SERVER_STARTUP_FAILURE',
        'retained_state': 'SERVER_STARTUP_ERROR_BEFORE_AGENT',
        'diagnostic_scheduled': 1,
        'agent_episodes_started': 0,
        'physical_model_requests': 0,
        'retained_grade': None,
        'retained_trace': None,
        'complete_paired_comparison': False,
        'compaction_causal_attribution': 'Unresolved; missing retained-source model behavior.',
        'server_error': 'llama_model_load: error loading model: invalid vector subscript; failed to load draft model',
        'root_cause': 'Unresolved. No allocation/OOM error appears in this log.',
        'startup_allocations': 1,
        'relaunches': 0,
        'inference_retries': 0,
        'frozen_execution_verified': True,
        'prior_evidence_files_verified': len(prior_evidence),
        'prior_compacted': {key: old_row[key] for key in [
            'state', 'physical_model_calls', 'compaction_requests', 'first_edit_call',
            'source_tool_ids_lost', 'literal_source_in_first_agent_request',
            'patch_nonempty', 'verdict', 'agent_error']},
        'prior_compacted_actions_after_prelude': compacted_actions,
        'new_owned_gpu_seconds': closeout['owned_gpu_seconds'],
        'owned_gpu_minutes_today': used / 60,
        'remaining_gpu_minutes_today': (plan['daily_gpu_limit_seconds'] - used) / 60,
        'additional_api_usd': 0,
        'additional_vertex_usd': 0,
        'cloud_allocations': 0,
        'owned_processes_released': True,
        'full_panel_parked': True,
        'next_action': 'Investigate draft-loader startup without changing the frozen condition. A further server launch requires explicit authorization under the no-relaunch rule. No broader panel or backend change is justified.',
    }
    save(OUT / 'adjudication.json', decision)
    report = f'''Retained-source control — October 22, 2026

Decision: INCONCLUSIVE_RETAINED_SERVER_STARTUP_FAILURE
The authorized retained-source control could not start. The local server exited
while loading its MTP draft model with "invalid vector subscript". No diagnostic
driver was dispatched, no model request was sent, and no retained grade or trace
exists. This is an infrastructure outcome, not a model task failure. No retry or
relaunch occurred, and no frozen execution file or serving setting was changed.

Verification
Fresh CPU preflight passed before allocation. The fixture, source-bound execution
files, baseline bundle, parked locator candidate, package versions, tokenizer and
ADK runtime source hashes passed their frozen checks. Recorded GGUF, draft, server
executable and template hashes passed; command and sampling match the prior run.
The server executable is a loader stub. Historical manifests did not include all
DLLs, so exact historical dependency bytes cannot be established retroactively.
Current DLL hashes are saved separately for future diagnosis. This is a provenance
limitation, not evidence that a DLL changed.
All {len(prior_evidence)} entries in the prior evidence manifest were reverified.

Startup finding
The main model initialized; draft loading failed before "model loaded", readiness,
or inference. The prior compacted startup loaded that same recorded draft/model
configuration successfully. No CUDA allocation or out-of-memory error is in the
failed log. GPU memory immediately before this allocation was 1202 MiB, versus
1789 MiB before the prior successful allocation; those snapshots do not explain
the failure. Unrelated desktop activity was preserved. Root cause remains unknown.

What the available trace establishes
The earlier compacted condition used 20 scripted read/search tools before live
decisions. Actual ADK compaction removed the previously read source from the first
live agent request. The model reread packets.py at call 22 and channels.py at 23,
restoring both exact sources with five charged tool calls remaining. It then
listed files, reread the helper and tests, ran failing tests and searched again.
No edit was attempted. It submitted an empty patch; independent grading found
5 failed / 1 passed. A later physical-request-cap denial prevented clean harness
finalization and remains recorded as AGENT_INFRASTRUCTURE_ERROR. The no-edit
submission happened before that denial.

This continuation adds no behavioral comparison. It cannot establish whether
retaining source prevents the reading loop. Source loss is observed, but the loop
continued after source was restored. Compaction may contribute; it is not proven
to cause the loop. Even a completed pair would cover one synthetic, fixed-order
task with a scripted late-reading prelude on the Q4_0/MTP stand-in, not broad
competition performance. The longer fabricated-old_string failure chain remains
unreproduced. There is no basis for a full panel, promotion or leaderboard claim.

Resources and release
New inference requests: 0. New API/Vertex/cloud allocation: $0.
Failed startup owned GPU allocation: {closeout['owned_gpu_seconds']:.2f} seconds.
Today: {used / 60:.2f}/240 GPU minutes; {(14400 - used) / 60:.2f} minutes remain.
Owned server and watchdog exited; port 8022 is closed. Release verification is
saved. The single-use allocation marker is retained and the full panel stays PARK.

Next justified action
Resolve or isolate the draft-loader startup issue, then run the same missing
retained control once under a new explicit relaunch authorization. Do not disable
MTP, change the backend, repeat the compacted arm or relax the diagnostic caps as
an implicit recovery. The witness never reached the stand; no verdict is invented.
'''
    (OUT / 'READOUT_2026-10-22.txt').write_text(report, encoding='utf-8')
    manifest = members(OUT)
    save(OUT / 'evidence-hashes.json', manifest)
    for rel, digest in manifest.items():
        assert sha(OUT / rel) == digest, rel
    save(OUT / 'final-verification.json', {
        'new_evidence_files_verified': len(manifest),
        'prior_evidence_files_verified': len(prior_evidence),
        'frozen_code_unchanged': True,
        'retained_inference_started': False,
        'owned_processes_released': True,
        'evidence_manifest_sha256': sha(OUT / 'evidence-hashes.json'),
    })
    print(json.dumps({key: decision[key] for key in ['decision', 'physical_model_requests', 'owned_gpu_minutes_today', 'remaining_gpu_minutes_today', 'owned_processes_released']}))
    print('Evidence sealed. A missing witness is not a guilty verdict.')


if __name__ == '__main__':
    main()
